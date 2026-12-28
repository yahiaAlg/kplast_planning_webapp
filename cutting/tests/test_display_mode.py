"""The Simplifié | Technique switch on the calculation and order pages (FS §11.5)."""
from django.urls import reverse

from cutting.models import CuttingJob
from cutting.tests import test_wizard_templates as screens
from cutting.tests.test_variant import OtherArticleCase
from cutting.tests.test_wizard import BODY
from refdata.models import PsfEntry


class DisplayModeTests(OtherArticleCase):
    to_quantity = screens.WizardScreenTests.to_quantity

    def switch(self, mode, back):
        response = self.client.post(reverse("core:set_display_mode"),
                                    {"display_mode": mode, "next": back})
        self.assertRedirects(response, back, fetch_redirect_response=False)
        return self.client.get(back)

    def test_tc69_switching_keeps_values_and_is_remembered(self):
        technical = self.to_quantity(BODY, action="use", entry=self.listed.pk)
        quantity = reverse("cutting:wizard_quantity")
        simple = self.switch("simple", quantity)
        for text in ("Matière nette", "Longueur (feuille)", "js/simple.js", 'class="piece"'):
            self.assertContains(simple, text)
        self.assertNotContains(simple, 'id="viewport"')
        self.assertNotContains(simple, "image.svg")  # nothing saved to download yet
        self.assertEqual(simple.context["plan"], technical.context["plan"])
        self.users["planner"].profile.refresh_from_db()
        self.assertEqual(self.users["planner"].profile.display_mode, "simple")

        confirm = reverse("cutting:wizard_confirm")
        self.client.post(confirm, {"shown": self.client.get(confirm).context["shown"]})
        job = CuttingJob.objects.latest("pk")
        page = reverse("cutting:job_detail", args=[job.pk])
        simple = self.client.get(page)
        self.assertContains(simple, reverse("cutting:simple_image", args=[job.pk, 1]))
        self.assertContains(simple, reverse("cutting:plan_print", args=[job.pk, 1]))
        self.assertContains(simple, "catalogue")  # code with its version
        self.assert_prints(job, "Simplifié")
        technical = self.switch("technical", page)
        self.assertContains(technical, 'id="viewport"')
        self.assertContains(technical, "catalogue")
        self.assert_prints(job, "Technique")

    def assert_prints(self, job, mode):
        """Prints use and name the mode on screen; CSV stays technical (FS §11.5)."""
        def get(name):
            return self.client.get(reverse(f"cutting:{name}", args=[job.pk, 1]))

        simple = mode == "Simplifié"
        plan, summary = get("plan_print"), get("summary_print")
        for page in (plan, summary):
            self.assertContains(page, f"Affichage : {mode}")
            self.assertContains(page, "catalogue")  # the code is read in its version
            check = self.assertContains if simple else self.assertNotContains
            check(page, "Longueur (feuille)")
            check(page, "Calculé, non vérifié sur plan" if "computed" == job.revisions.get(
                ).snapshot["plan"]["data_status"] else "Vérifié sur plan technique")
        check = self.assertContains if simple else self.assertNotContains
        check(plan, "Matière nette")
        check = self.assertNotContains if simple else self.assertContains
        check(plan, "Bilan des surfaces")
        check(summary, "SHA-256")
        for name in ("comparison_print", "trail_print"):  # no simplified form: named as such
            self.assertContains(get(name), "Affichage : Technique")
        self.assertIn("Rendement (%)", get("summary_csv").content.decode("utf-8-sig"))

    def test_unknown_mode_is_ignored(self):
        self.client.force_login(self.users["planner"])
        self.client.post(reverse("core:set_display_mode"), {"display_mode": "x"})
        self.users["planner"].profile.refresh_from_db()
        self.assertEqual(self.users["planner"].profile.display_mode, "")


class SimplifiedFormTests(OtherArticleCase):
    def setUp(self):
        super().setUp()
        self.client.force_login(self.users["planner"])
        self.client.post(reverse("cutting:wizard_material"),
                         {"material": self.listed.sheet.raw_material.pk})
        self.url = reverse("cutting:wizard_dimensions")

    def test_switch_keeps_what_was_typed_per_can(self):
        typed = {**BODY, "flan_height": "65.2", "cans_per_blank": "2", "can_height": ""}
        response = self.client.post(self.url, {**typed, "display_mode": "simple"})
        self.assertRedirects(response, self.url, fetch_redirect_response=False)
        response = self.client.get(self.url)
        self.assertContains(response, "Dimension flan : Longueur")
        self.assertEqual(response.context["form"]["flan_height"].value(), "32.6")
        self.client.post(self.url, {**typed, "flan_height": "32.6", "display_mode": "technical"})
        self.assertEqual(self.client.get(self.url).context["form"]["flan_height"].value(), "65.2")

    def test_simplified_entry_is_the_same_entry(self):
        self.client.post(reverse("core:set_display_mode"), {"display_mode": "simple"})
        self.client.post(self.url, BODY)  # one can per flan: the same figures
        response = self.client.get(reverse("cutting:wizard_check"))
        self.assertEqual(response.context["result"].kind, "match")
        halved = {**BODY, "flan_height": str(float(BODY["flan_height"]) / 2),
                  "cans_per_blank": "2"}
        self.client.post(self.url, halved)
        self.assertEqual(self.client.session["wizard"]["dimensions"]["flan_height"],
                         f'{float(BODY["flan_height"]):g}')

    def test_differences_are_per_can_and_worded(self):
        data = {**BODY, "material": self.listed.sheet.raw_material.pk,
                "flan_length": str(float(BODY["flan_length"]) + 70)}
        self.client.post(reverse("core:set_display_mode"), {"display_mode": "simple"})
        report = self.client.post(reverse("calc_api:psf_check"), data).json()
        self.assertIn("Dimension flan : Largeur", [x["label"] for x in report["differences"]])


class SavedEntryModeTests(OtherArticleCase):
    """Saved-entry screens and the bundle count (FS §11.5)."""

    def setUp(self):
        super().setUp()
        self.client.force_login(self.users["methods"])

    def mode(self, mode):
        self.client.post(reverse("core:set_display_mode"), {"display_mode": mode})

    def test_facts_use_the_words_of_the_mode(self):
        entry = PsfEntry.objects.filter(product__cans_per_blank=2).first()
        # an active entry cannot be validated: that page answers 409 and still shows the facts
        for name, status in (("entry_detail", 200), ("entry_validate", 409)):
            url = reverse(f"cutting:{name}", args=[entry.pk])
            self.mode("technical")
            self.assertContains(self.client.get(url), "BBL (mm)", status_code=status)
            self.mode("simple")
            simple = self.client.get(url)
            for text in ("Dimension flan : Longueur (mm)", "Nbre flan ou coupe / feuille",
                         'value="technical"'):  # the last one: the switch is there
                self.assertContains(simple, text, status_code=status)
            self.assertNotContains(simple, "BBL (mm)", status_code=status)
            self.assertEqual(simple.context["flan_per_can"], entry.product.welding_height / 2)

    def test_switching_a_correction_keeps_what_was_typed(self):
        url = reverse("cutting:entry_correct", args=[self.listed.pk])
        first = self.client.get(url).context
        typed = {name: first[form][name].value() or ""
                 for form in ("form", "layout_form") for name in first[form].fields
                 if name != "confirmed"}
        typed.update(flan_height="65.2", cans_per_blank="2", t1="3.5")
        for mode, length in (("simple", "32.6"), ("technical", "65.2")):
            response = self.client.post(url, {**typed, "display_mode": mode}, follow=True)
            self.assertEqual(response.context["form"]["flan_height"].value(), length)
            self.assertEqual(response.context["layout_form"]["t1"].value(), "3.5")
            typed["flan_height"] = length
        self.assertEqual(PsfEntry.objects.get(pk=self.listed.pk).status, self.listed.status)

    def test_switching_a_variant_keeps_what_was_typed(self):
        url = reverse("cutting:entry_variant", args=[self.listed.pk, self.material().pk])
        response = self.client.post(url, {"t1": "20", "display_mode": "simple"}, follow=True)
        self.assertEqual(response.context["form"]["t1"].value(), "20")

    def test_bundle_count_keeps_its_result(self):
        url = reverse("cutting:wizard_bundle", args=[self.material().pk])
        query = {"mode": "estimate", "entry": self.listed.pk}
        self.mode("technical")
        technical = self.client.get(url, query)
        self.mode("simple")
        simple = self.client.get(url, query)
        self.assertContains(simple, "Nbre flan ou coupe / feuille")
        self.assertContains(simple, "Largeur (feuille)")
        self.assertEqual(simple.context["count"]["pieces"], technical.context["count"]["pieces"])
