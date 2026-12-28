"""Wizard steps 1 to 5 (FS §10.1, §6.5; TC-62, TC-65, TC-70, TC-83). Templates are stubbed until
they are written."""
from decimal import Decimal as D

from django.test import override_settings
from django.urls import reverse

from cutting.models import CuttingJob, OrderEntry
from cutting.tests.test_variant import OtherArticleCase
from refdata.models import CatalogueVersion, CuttingProduct, PsfEntry, Sheet

STUBS = {f"cutting/wizard_{n}.html": ""
         for n in ("material", "dimensions", "check", "quantity", "confirm", "bundle")}
TEMPLATES = [{"BACKEND": "django.template.backends.django.DjangoTemplates", "OPTIONS": {
    "loaders": [("django.template.loaders.locmem.Loader", STUBS)]}}]
BODY = {"part": "body", "diameter": "73", "can_height": "101", "sheet_length": "926",
        "flan_height": "105.1", "flan_length": "229.97"}
NEW_BODY = {**BODY, "can_height": "90", "flan_height": "94.1"}  # TC-65
QUANTITY = {"quantity": "1000", "unit": "blanks", "reject_allowance": ""}
SAVED = (CuttingJob, OrderEntry, PsfEntry, CuttingProduct, Sheet, CatalogueVersion)


@override_settings(TEMPLATES=TEMPLATES)
class WizardTests(OtherArticleCase):
    def url(self, name):
        return reverse(f"cutting:wizard_{name}")

    def post(self, name, data):
        return self.client.post(self.url(name), data)

    def test_steps_keep_the_input_and_reset_the_calculation(self):
        self.client.force_login(self.users["planner"])
        self.assertRedirects(self.client.get(self.url("dimensions")), self.url("material"))
        material = self.listed.sheet.raw_material
        self.assertRedirects(self.post("material", {"material": material.pk}),
                             self.url("dimensions"))
        self.assertRedirects(self.post("dimensions", BODY), self.url("check"))
        context = self.client.get(self.url("check")).context
        self.assertEqual((context["result"].kind, context["entry"]), ("match", self.listed))
        form = self.client.get(self.url("dimensions")).context["form"]
        self.assertEqual(form["flan_height"].value(), "105.1")

        session = self.client.session
        session["wizard"] = {**session["wizard"], "calculation": 1}
        session.save()
        self.post("dimensions", BODY)
        self.assertIn("calculation", self.client.session["wizard"])  # unchanged input
        self.post("dimensions", {**BODY, "can_height": "90", "flan_height": "94.1"})
        self.assertNotIn("calculation", self.client.session["wizard"])

    def test_bundle_fixes_the_sheet_and_errors_stay_on_the_step(self):
        self.client.force_login(self.users["planner"])
        material = self.material()  # saved without an article code (TC-83)
        form = self.client.get(self.url("material")).context["form"]
        self.assertIn(material.designation,
                      "".join(str(label) for _v, label in form.fields["material"].choices))
        self.post("material", {"material": material.pk})
        response = self.client.get(self.url("dimensions"))
        self.assertNotIn("sheet_length", response.context["form"].fields)
        self.assertEqual(response.context["sheet"].raw_material, material)
        response = self.post("dimensions", {**BODY, "overlap": "3"})
        self.assertEqual(response.status_code, 400)
        self.assertNotIn("dimensions", self.client.session["wizard"])

    def test_viewer_is_refused(self):
        self.client.force_login(self.users["viewer"])
        self.assertEqual(self.client.get(self.url("material")).status_code, 403)


@override_settings(TEMPLATES=TEMPLATES)
class WizardCalculationTests(OtherArticleCase):
    url, post = WizardTests.url, WizardTests.post

    def typed(self, data, material=None):
        self.client.force_login(self.users["planner"])
        self.post("material", {"material": (material or self.listed.sheet.raw_material).pk})
        self.assertRedirects(self.post("dimensions", data), self.url("check"))
        return self.client.get(self.url("check")).context

    def use(self, entry):
        return self.post("check", {"action": "use", "entry": entry.pk})

    def calculate(self, data=QUANTITY):
        self.assertRedirects(self.post("quantity", data), self.url("quantity"))
        return self.client.get(self.url("quantity")).context

    def saved(self):
        return [model.objects.count() for model in SAVED]

    def state(self):
        return self.client.session["wizard"]

    def test_match_replaces_typed_values_and_calculates_without_saving(self):  # TC-62, TC-70
        before = self.saved()
        context = self.typed({**BODY, "flan_height": "105.12", "sheet_length": "926.5"})
        self.assertEqual((context["result"].kind, context["can_keep"]), ("match", False))
        self.assertEqual({d.field for d in context["result"].differences},
                         {"flan_height", "sheet_length"})
        self.assertEqual(self.post("check", {"action": "keep"}).status_code, 409)
        self.assertRedirects(self.client.get(self.url("quantity")), self.url("check"))

        self.assertRedirects(self.use(self.listed), self.url("quantity"))
        self.assertEqual((self.state()["dimensions"]["flan_height"],
                          self.state()["dimensions"]["sheet_length"]), ("105.1", "926"))
        self.assertNotIn("svg", self.client.get(self.url("quantity")).context)
        context = self.calculate()
        self.assertEqual(context["plan"]["result"]["pieces_per_sheet"], 36)
        self.assertEqual(context["snapshot"]["psf_code"], self.listed.article_code)
        self.assertNotIn("job", context["snapshot"])
        self.assertTrue(context["svg"].startswith("<svg"))
        self.assertIsNone(context["proposal"])
        self.assertEqual(self.saved(), before)
        self.listed.refresh_from_db()
        self.assertIsNone(self.listed.last_used_at)

        self.post("dimensions", {**BODY, "can_height": "90", "flan_height": "94.1"})
        self.assertNotIn("choice", self.state())
        self.assertNotIn("calculation", self.state())

    def test_kept_as_new_shows_the_proposed_code_and_saves_nothing(self):  # TC-65
        before = self.saved()
        context = self.typed(NEW_BODY)
        self.assertEqual((context["result"].kind, context["can_keep"]), ("same_part", True))
        self.assertRedirects(self.post("check", {"action": "keep"}), self.url("quantity"))
        context = self.calculate()
        self.assertEqual(context["proposal"]["code"], "D04110311")
        self.assertEqual(context["plan"]["result"]["pieces_per_sheet"], 40)
        self.assertEqual(context["plan"]["data_status"], "computed")
        self.assertEqual(self.saved(), before)

    def test_proposed_segments_are_marked(self):
        self.typed({**BODY, "sheet_length": "1100"})
        self.post("check", {"action": "keep"})
        segments = self.calculate()["proposal"]["segments"]
        self.assertEqual([s["value"] for s in segments if s["proposed"]], ["15"])

    def test_using_the_entry_of_a_warning_takes_its_values_and_soudure(self):
        context = self.typed({**BODY, "can_height": "90", "reserve_band": "3"})
        entry = context["entry"]
        self.assertEqual(context["result"].kind, "close")
        self.assertEqual([n.field for n in context["notices"]], ["reserve_band"])
        self.assertRedirects(self.use(entry), self.url("quantity"))
        dimensions = self.state()["dimensions"]
        self.assertEqual(D(dimensions["can_height"]), entry.product.can_height)
        self.assertEqual(D(dimensions["reserve_band"]), entry.product.reserve_band)
        self.assertEqual(self.client.get(self.url("check")).context["result"].kind, "match")

    def test_bundle_keeps_its_article(self):  # TC-75
        material = self.material()
        data = {k: v for k, v in BODY.items() if k != "sheet_length"}
        context = self.typed(data, material)
        self.assertEqual(context["order_material"], material)
        self.use(self.listed)
        context = self.calculate()
        self.assertEqual(context["plan"]["result"]["pieces_per_sheet"], 36)
        self.assertIn("W-COUNT", [w["code"] for w in context["plan"]["warnings"]])
        self.assertEqual(self.state()["material"], material.pk)

    def test_an_article_that_cannot_give_the_sheet_is_replaced_by_the_entrys(self):
        context = self.typed({**BODY, "sheet_length": "926"}, self.material("coil", 962))
        entry = context["entry"]
        self.assertEqual(context["result"].kind, "close")  # one difference: the width
        self.assertEqual(context["order_material"], entry.sheet.raw_material)
        self.use(entry)
        self.assertEqual(self.state()["material"], entry.sheet.raw_material_id)
        self.assertEqual(self.calculate()["plan"]["result"]["pieces_per_sheet"], 36)

    def test_bad_quantity_and_stale_choice(self):
        self.typed(BODY)
        self.assertEqual(self.post("check", {"action": "use", "entry": "0"}).status_code, 409)
        self.use(self.listed)
        response = self.post("quantity", {**QUANTITY, "quantity": "0"})
        self.assertEqual(response.status_code, 400)
        self.assertNotIn("svg", response.context)
        self.assertNotIn("calculation", self.state())

    def test_new_entry_saved_meanwhile_goes_back_to_the_check(self):
        self.typed(NEW_BODY)
        self.post("check", {"action": "keep"})
        self.post("quantity", QUANTITY)
        self.save(self.body())
        self.assertRedirects(self.client.get(self.url("quantity")), self.url("check"))
        self.assertNotIn("choice", self.state())


@override_settings(TEMPLATES=TEMPLATES)
class WizardOrderTests(OtherArticleCase):
    url, post = WizardTests.url, WizardTests.post
    typed, use = WizardCalculationTests.typed, WizardCalculationTests.use
    calculate, saved = WizardCalculationTests.calculate, WizardCalculationTests.saved
    state = WizardCalculationTests.state

    def shown(self):
        return self.client.get(self.url("confirm")).context

    def confirm(self, **data):
        return self.post("confirm", {"shown": self.shown()["shown"], **data})

    def verified(self):
        """The box ticked and every asked value typed again."""
        form = self.shown()["check_form"]
        return {"checked": "on", **{name: str(value) for name, value in form.values.items()}}

    def start(self, entry, **data):
        self.client.force_login(self.users["planner"])
        return self.client.post(reverse("cutting:wizard_entry", args=[entry.pk]), data)

    def ordered(self, response):
        job = CuttingJob.objects.latest("pk")
        self.assertRedirects(response, reverse("cutting:job_detail", args=[job.pk]),
                             fetch_redirect_response=False)
        self.assertNotIn("wizard", self.client.session)
        return job

    def test_confirming_saves_the_order_once(self):
        self.typed(BODY)
        self.use(self.listed)
        self.assertRedirects(self.client.get(self.url("confirm")), self.url("quantity"),
                             fetch_redirect_response=False)
        self.calculate()
        summary = self.shown()["summary"]
        self.assertEqual((summary["new"], summary["code"], summary["sheets"]),
                         (False, self.listed.article_code, 29))  # 1 % default reject
        job = self.ordered(self.confirm())
        self.assertEqual((job.status, job.current_revision.entry_link.entry),
                         ("calculated", self.listed))
        self.assertRedirects(self.client.get(self.url("confirm")), self.url("material"))

    def test_new_entry_needs_the_confirmation_and_the_figures_shown(self):
        before = self.saved()
        self.typed(NEW_BODY)
        self.post("check", {"action": "keep"})
        self.calculate()
        self.assertEqual(self.shown()["proposal"]["code"], "D04110311")
        response = self.post("confirm", {"shown": "other", **self.verified()})
        self.assertEqual(response.status_code, 409)
        self.assertEqual(self.saved(), before)
        job = self.ordered(self.confirm(**self.verified()))
        entry = job.current_revision.entry_link.entry
        self.assertEqual((entry.status, entry.article_code), ("draft", "D04110311"))

    def refused(self, **data):
        before = self.saved()
        response = self.confirm(**data)
        self.assertEqual((response.status_code, self.saved()), (400, before))
        return response.context["check_form"].errors

    def test_new_entry_without_box_or_retyped_values_is_refused(self):  # TC-71
        self.typed(NEW_BODY)
        self.post("check", {"action": "keep"})
        self.calculate()
        context = self.shown()
        self.assertEqual(context["closest"], self.listed)
        self.assertEqual([d["field"] for d in context["differences"]],
                         ["can_height", "flan_height"])
        self.assertIn({"label": "Hauteur boîte", "value": "90"}, context["typed"])
        good = self.verified()
        self.assertEqual(set(good), {"checked", "retype_can_height", "retype_flan_height"})
        self.assertIn("checked", self.refused())
        self.assertIn("checked", self.refused(**{**good, "checked": ""}))
        self.assertIn("retype_can_height", self.refused(checked="on"))
        self.assertIn("retype_flan_height",
                      self.refused(**{**good, "retype_flan_height": "94.2"}))
        self.ordered(self.confirm(**{**good, "retype_flan_height": "94.10"}))

    def test_a_new_result_still_shows_the_closest_entry(self):
        self.typed({**NEW_BODY, "sheet_length": "1100"})
        self.assertEqual(self.client.get(self.url("check")).context["result"].kind, "new")
        self.post("check", {"action": "keep"})
        self.calculate()
        context = self.shown()
        self.assertEqual(context["closest"].product.cut_reference.part_kind, "body")
        self.assertIn("retype_sheet_length", context["check_form"].fields)

    def test_without_a_comparable_entry_the_blank_is_retyped(self):
        end = PsfEntry.objects.get(sheet__internal_id="SH-E99-CR")
        sheet = Sheet.objects.filter(nature="1", profile="scroll", height=end.sheet.height,
                                     mean_width=end.sheet.mean_width).first()
        blank = end.product.blank_diameter
        self.typed({"part": "end", "diameter": str(end.product.diameter),
                    "sheet_length": str(sheet.mean_width), "blank_diameter": str(blank)},
                   sheet.raw_material)
        self.post("check", {"action": "keep"})
        self.calculate()
        context = self.shown()
        self.assertIsNone(context["closest"])
        self.assertEqual(context["check_form"].values, {"retype_blank_diameter": blank})
        self.ordered(self.confirm(**self.verified()))

    def test_entry_saved_meanwhile_is_proposed(self):
        self.typed(NEW_BODY)
        self.post("check", {"action": "keep"})
        self.calculate()
        data = {"shown": self.shown()["shown"], **self.verified()}
        self.save(self.body())
        self.assertRedirects(self.post("confirm", data), self.url("check"))
        self.assertEqual(CuttingJob.objects.count(), 0)

    def test_every_listed_entry_starts_at_the_quantity(self):
        for entry in PsfEntry.objects.all():
            with self.subTest(entry=str(entry)):
                self.assertRedirects(self.start(entry), self.url("quantity"),
                                     fetch_redirect_response=False)
                self.calculate()
                job = self.ordered(self.confirm())
                revision = job.current_revision
                self.assertEqual((revision.entry_link.entry, revision.sheet, revision.psf_code),
                                 (entry, entry.sheet, entry.article_code))

    def test_start_on_another_article(self):
        material = self.material()
        self.assertRedirects(self.start(self.listed, material=material.pk),
                             self.url("quantity"), fetch_redirect_response=False)
        self.assertEqual(self.calculate()["plan"]["result"]["pieces_per_sheet"], 36)
        other = self.material(sheet_length=D(1200))
        for wanted in (other.pk, "x"):
            self.assertRedirects(self.start(self.listed, material=wanted), self.url("material"),
                                 fetch_redirect_response=False)

    def test_article_filters(self):
        self.client.force_login(self.users["planner"])
        bundle = self.material()
        response = self.client.get(self.url("material"), {"supply_form": "bundle",
                                                         "width": "952", "thickness": "x"})
        field = response.context["form"].fields["material"]
        self.assertEqual(list(field.queryset), [bundle])

    def test_bundle_declared_and_estimate(self):  # FS §6.5
        self.client.force_login(self.users["planner"])
        material = self.material(sheet_length=D(1200), sheets_per_bundle=10)
        url = reverse("cutting:wizard_bundle", args=[material.pk])
        before = self.saved()
        count = self.client.get(url, {"mode": "declared", "declared_count": "32",
                                      "quantity": "1000"}).context["count"]
        self.assertEqual((count["status"], count["sheets"], count["bundles"], count["can_order"]),
                         ("unverified", 32, 4, False))
        count = self.client.get(url, {"mode": "estimate", "entry": self.listed.pk,
                                      "quantity": "1000"}).context["count"]
        self.assertEqual((count["pieces"], count["declared"], count["status"], count["sheets"]),
                         (45, 32, "mismatch", 23))
        self.assertFalse(count["can_order"])
        response = self.client.get(url, {"mode": "estimate", "code": "D99999999"})
        self.assertEqual(response.status_code, 400)
        self.assertEqual(self.saved(), before)

    def test_bundle_estimate_by_a_shared_code(self):
        self.client.force_login(self.users["planner"])
        url = reverse("cutting:wizard_bundle", args=[self.material().pk])
        self.save(self.body())
        self.save(self.body(can_height=D(80), flan_height=D("84.1")))
        response = self.client.get(url, {"mode": "estimate", "code": "d04110311"})
        self.assertEqual((response.status_code, len(response.context["candidates"])), (400, 2))
        chosen = response.context["candidates"][0]
        count = self.client.get(url, {"mode": "estimate", "entry": chosen.pk}).context["count"]
        self.assertEqual((count["entry"], count["can_order"]), (chosen, True))


class CodeCheckApiTests(OtherArticleCase):
    def check(self, **changes):
        data = {"material": self.listed.sheet.raw_material_id, **BODY, **changes}
        return self.client.post(reverse("calc_api:psf_check"), data,
                                content_type="application/json")

    def setUp(self):
        super().setUp()
        self.client.force_login(self.users["planner"])

    def test_match_names_the_replaced_values(self):  # TC-62
        body = self.check(flan_height=105.12, reserve_band="3").json()
        self.assertEqual((body["kind"], body["entry"]["id"], body["can_keep"]),
                         ("match", self.listed.pk, False))
        self.assertEqual([(d["field"], d["typed"], d["known"]) for d in body["differences"]],
                         [("flan_height", "105,12", "105,1")])
        self.assertEqual([n["field"] for n in body["notices"]], ["reserve_band"])

    def test_warnings_name_the_field_and_hint(self):  # TC-63, TC-64
        body = self.check(flan_length="299.97").json()
        self.assertEqual(body["kind"], "close")
        self.assertIn("BBL : saisi 299,97, enregistré 229,97",
                      body["differences"][0]["message"])
        self.assertIn("H-FLAN-LENGTH", [h["code"] for h in body["hints"]])
        body = self.check(flan_height="229.97", flan_length="105.1").json()
        self.assertIn("H-SWAP", [h["code"] for h in body["hints"]])

    def test_new_and_incomplete_input_save_nothing(self):
        before = (PsfEntry.objects.count(), Sheet.objects.count())
        body = self.check(sheet_length="1100", can_height="90").json()
        self.assertEqual((body["kind"], body["entry"], body["can_use"], body["differences"]),
                         ("new", None, False, []))
        response = self.check(flan_height="")
        self.assertEqual((response.status_code, response.json()["error"]["field"]),
                         (400, "flan_height"))
        self.assertEqual(self.check(material="x").json()["error"]["field"], "material")
        self.assertEqual((PsfEntry.objects.count(), Sheet.objects.count()), before)

    def test_bad_body_and_signed_out(self):
        url = reverse("calc_api:psf_check")
        self.assertEqual(self.client.post(url, "[", content_type="application/json").status_code,
                         400)
        self.assertEqual(self.client.get(url).status_code, 405)
        self.client.logout()
        self.assertEqual(self.check().status_code, 403)
