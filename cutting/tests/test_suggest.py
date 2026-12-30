"""Smart detection while dimensions are typed (update 3.5, S4-S9)."""
from django.urls import reverse

from cutting.tests.test_variant import OtherArticleCase
from refdata.models import PsfEntry

# Entry D02110111 (diameter 52, can height 73, sheet 1000), BBL still being typed.
TYPING = {"part": "body", "diameter": "52", "can_height": "73", "sheet_length": "1000",
          "flan_height": "76,7", "flan_length": "165", "field": "flan_length"}


class SuggestCase(OtherArticleCase):
    url = reverse("calc_api:psf_suggest")
    check_url = reverse("calc_api:psf_check")

    def setUp(self):
        super().setUp()
        self.entry = PsfEntry.objects.select_related("sheet__raw_material", "product").get(
            article_code="D02110111", sheet__length=1000, product__diameter=52)
        self.article = self.entry.sheet.raw_material
        self.client.force_login(self.users["planner"])

    def suggest(self, **changes):
        return self.client.post(self.url, {"material": self.article.pk, **TYPING, **changes})

    def first(self, **changes):
        return self.suggest(**changes).json()["suggestions"][0]

    def simple(self):
        self.client.post(reverse("core:set_display_mode"), {"display_mode": "simple"})


class SuggestTests(SuggestCase):
    def test_partial_input_proposes_the_entry_and_what_fills_the_rest(self):
        found = self.first()
        self.assertEqual((found["id"], found["code"]), (self.entry.pk, "D02110111"))
        self.assertEqual(found["differs"], ["BBL : saisi 165, enregistré 165,54"])
        self.assertLessEqual({"flan_length": "165,54", "reserve_band": "2,5", "overlap": "0,45",
                              "cans_per_blank": "1", "profile": "rect"}.items(),
                             found["fill"].items())
        self.assertNotIn("thickness", found["fill"])  # the article gives it
        self.assertIn("feuille 0,15 × 926 × 1000 mm", found["values"])

    def test_a_single_box_is_enough(self):
        found = self.suggest(diameter="", can_height="", sheet_length="", flan_height="",
                             flan_length="165,5").json()
        self.assertEqual(found["suggestions"][0]["id"], self.entry.pk)

    def test_nothing_close_says_what_was_searched(self):
        found = self.suggest(flan_length="999").json()
        self.assertEqual((found["suggestions"], found["message"]),
                         ([], "Aucune entrée proche pour BBL 999."))

    def test_archived_entries_are_left_out(self):
        PsfEntry.objects.filter(pk=self.entry.pk).update(status="archived")
        self.assertNotIn(self.entry.pk, [s["id"] for s in self.suggest().json()["suggestions"]])

    def test_direct_entry_fills_the_sheet_too(self):
        data = {**TYPING, "nature": self.article.nature, "thickness": "0,15", "sheet_width": "926"}
        found = self.client.post(self.url, data).json()["suggestions"][0]
        self.assertEqual(found["id"], self.entry.pk)
        self.assertEqual((found["fill"]["thickness"], found["fill"]["sheet_width"]),
                         ("0,15", "926"))

    def test_bundle_fixes_the_sheet(self):
        bundle = self.material()  # 0,16 x 952 x 926
        found = self.suggest(material=bundle.pk, diameter="73", can_height="101",
                             flan_height="105,1", flan_length="229", sheet_length="").json()
        first = found["suggestions"][0]
        self.assertEqual(first["id"], self.listed.pk)
        self.assertEqual(first["imposed"], [])
        other = self.suggest(material=bundle.pk).json()["suggestions"][0]
        self.assertIn("Longueur de feuille : 1000 (matière choisie : 926)", other["imposed"])

    def test_simplified_mode_reads_and_fills_the_flan_per_can(self):
        entry = PsfEntry.objects.filter(product__cans_per_blank=2).select_related(
            "sheet__raw_material", "product").first()
        per_can = entry.product.welding_height / 2
        data = {"material": entry.sheet.raw_material_id, "part": "body", "cans_per_blank": "2",
                "diameter": str(entry.product.diameter), "field": "flan_height",
                "flan_height": str(per_can).replace(".", ",")}
        self.simple()
        found = {s["id"]: s for s in self.client.post(self.url, data).json()["suggestions"]}
        self.assertEqual(found[entry.pk]["fill"]["flan_height"],
                         f"{per_can.normalize():f}".replace(".", ","))

    def test_refused_requests(self):
        self.assertEqual(self.suggest(field="nature").status_code, 400)
        self.assertEqual(self.suggest(material="x").status_code, 400)
        self.assertEqual(self.client.get(self.url).status_code, 405)
        self.client.force_login(self.users["viewer"])
        self.assertEqual(self.suggest().status_code, 403)
        self.client.logout()
        self.assertEqual(self.suggest().status_code, 403)


class LiveCheckTests(SuggestCase):
    def check(self, **changes):
        data = {"material": self.article.pk, **TYPING, "flan_length": "165,5", **changes}
        return self.client.post(self.check_url, data).json()

    def test_exact_match_gives_the_soudure_values(self):
        report = self.check()
        self.assertEqual((report["kind"], report["entry"]["id"]), ("match", self.entry.pk))
        self.assertEqual(report["fill"], {"reserve_band": "2,5", "overlap": "0,45"})

    def test_new_codification_says_what_was_searched_and_offers_to_create(self):
        report = self.check(diameter="61", flan_height="80", flan_length="200", sheet_length="900")
        self.assertEqual((report["kind"], report["can_create"]), ("new", True))
        self.assertNotIn("fill", report)
        self.assertEqual(report["searched"], "Corps 3 pièces · Ø61 · h 73 · Hw 80 · BBL 200"
                         " · feuille 0,15 × 926 × 900 mm")
        self.client.force_login(self.users["viewer"])
        self.assertFalse(self.check(diameter="61", sheet_length="900",
                                    flan_length="200", flan_height="80")["can_create"])

    def test_direct_entry_is_checked_without_an_article(self):
        data = {**TYPING, "nature": self.article.nature, "thickness": "0,15",
                "sheet_width": "926", "flan_length": "165,5"}
        report = self.client.post(self.check_url, data).json()
        self.assertEqual((report["kind"], report["entry"]["id"]), ("match", self.entry.pk))
        data.update(thickness="0,5", flan_length="100")  # a sheet no article has
        self.assertEqual(self.client.post(self.check_url, data).json()["kind"], "new")


class DecimalCommaTests(SuggestCase):
    def test_step_2_takes_a_comma_and_keeps_a_point(self):
        session = self.client.session
        session["wizard"] = {"material": self.article.pk}
        session.save()
        response = self.client.post(reverse("cutting:wizard_dimensions"),
                                    {**TYPING, "flan_length": "165,54"})
        self.assertRedirects(response, reverse("cutting:wizard_check"))
        self.assertEqual(self.client.session["wizard"]["dimensions"]["flan_length"], "165.54")

    def test_direct_entry_takes_a_comma(self):
        response = self.client.post(reverse("cutting:wizard_typed"), {
            **TYPING, "nature": self.article.nature, "thickness": "0,15", "sheet_width": "926",
            "flan_length": "165,54"})
        self.assertRedirects(response, reverse("cutting:wizard_check"))
        self.assertEqual(self.client.session["typed"]["thickness"], "0.15")

    def test_both_screens_carry_the_live_help(self):
        session = self.client.session
        session["wizard"] = {"material": self.article.pk}
        session.save()
        for page in ("cutting:wizard_dimensions", "cutting:wizard_typed"):
            response = self.client.get(reverse(page))
            for text in ('id="live-check"', 'id="picked"', "js/suggest.js", "js/codecheck.js",
                         self.url, 'inputmode="decimal"'):
                self.assertContains(response, text)
