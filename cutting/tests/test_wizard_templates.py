"""Wizard screens 1 to 5 and "add raw material and return", with the real templates (7a, 7b)."""
from django.urls import reverse

from cutting.tests.test_variant import OtherArticleCase
from cutting.tests.test_wizard import BODY, NEW_BODY, QUANTITY


class WizardScreenTests(OtherArticleCase):
    def test_steps_one_to_three_render(self):
        self.client.force_login(self.users["planner"])
        material = self.listed.sheet.raw_material
        response = self.client.get(reverse("cutting:wizard_material"))
        self.assertContains(response, "?next=wizard")
        self.assertContains(response, 'aria-current="step"')
        self.client.post(reverse("cutting:wizard_material"), {"material": material.pk})
        response = self.client.get(reverse("cutting:wizard_dimensions"))
        self.assertContains(response, 'data-name="flan_height"')
        for data, action in ((BODY, 'value="use"'), (NEW_BODY, 'value="keep"')):
            self.client.post(reverse("cutting:wizard_dimensions"), data)
            self.assertContains(self.client.get(reverse("cutting:wizard_check")), action)

    def test_article_form_renders_and_keeps_the_return_address(self):
        self.client.force_login(self.users["planner"])
        response = self.client.get(reverse("refdata:material_create") + "?next=wizard")
        self.assertContains(response, 'name="supply_form"')
        self.assertNotContains(response, "action=\"/materials")

    def to_quantity(self, data, **check):
        self.client.force_login(self.users["planner"])
        material = self.listed.sheet.raw_material
        self.client.post(reverse("cutting:wizard_material"), {"material": material.pk})
        self.client.post(reverse("cutting:wizard_dimensions"), data)
        self.client.post(reverse("cutting:wizard_check"), check)
        url = reverse("cutting:wizard_quantity")
        response = self.client.get(url)
        self.assertContains(response, 'name="quantity"')
        self.assertNotContains(response, 'id="viewport"')  # BR-21
        self.client.post(url, QUANTITY)
        return self.client.get(url)

    def test_saved_entry_is_calculated_and_confirmed(self):
        response = self.to_quantity(BODY, action="use", entry=self.listed.pk)
        for text in ('id="viewport"', 'id="cards"', "js/explain.js",
                     reverse("cutting:wizard_confirm")):
            self.assertContains(response, text)
        self.assertNotContains(response, "Nouvelle codification proposée")
        response = self.client.get(reverse("cutting:wizard_confirm"))
        self.assertContains(response, 'name="shown"')
        self.assertNotContains(response, 'name="retype_')

    def test_new_entry_is_proposed_and_asks_for_the_values_again(self):
        response = self.to_quantity(NEW_BODY, action="keep")
        self.assertContains(response, "D04110311")
        url = reverse("cutting:wizard_confirm")
        response = self.client.get(url)
        for text in ('name="checked"', 'name="retype_can_height"', "table-warning",
                     "Corriger la saisie", "Enregistrer la nouvelle codification"):
            self.assertContains(response, text)
        response = self.client.post(url, {"shown": response.context["shown"]})
        self.assertContains(response, "text-danger", status_code=400)

    def test_history_lists_entries_that_can_be_ordered(self):
        self.client.force_login(self.users["planner"])
        self.assertContains(self.client.get(reverse("cutting:wizard_material")),
                            reverse("cutting:entry_list"))
        url = reverse("cutting:entry_list")
        order = reverse("cutting:wizard_entry", args=[self.listed.pk])
        material = self.listed.sheet.raw_material
        response = self.client.get(url, {"material": material.pk})
        self.assertContains(response, order)
        self.assertContains(response, f'name="material" value="{material.pk}"')
        self.client.force_login(self.users["viewer"])
        self.assertNotContains(self.client.get(url), order)

    def test_typed_dimensions_offers_the_articles_or_to_add_one(self):
        self.client.force_login(self.users["planner"])
        url = reverse("cutting:wizard_typed")
        self.assertContains(self.client.get(url), 'name="sheet_width"')
        sheet = self.listed.sheet
        data = {**BODY, "nature": sheet.nature, "thickness": str(sheet.thickness),
                "sheet_width": str(sheet.width), "sheet_length": str(sheet.length)}
        self.material(width=sheet.width, sheet_length=sheet.length)
        self.assertContains(self.client.post(url, data), 'name="material"')
        response = self.client.post(url, {**data, "sheet_width": "700"})
        for text in ("supply_form=coil", "supply_form=bundle"):
            self.assertContains(response, text)

    def test_bundle_count_shows_the_mismatch_and_the_order_button(self):
        self.client.force_login(self.users["planner"])
        material = self.material()
        url = reverse("cutting:wizard_bundle", args=[material.pk])
        self.client.post(reverse("cutting:wizard_material"), {"material": material.pk})
        self.assertContains(self.client.get(reverse("cutting:wizard_dimensions")), url)
        response = self.client.get(url, {"mode": "declared", "declared_count": "32",
                                         "quantity": "1000"})
        self.assertContains(response, "non vérifié")
        response = self.client.get(url, {"mode": "estimate", "entry": self.listed.pk})
        count = response.context["count"]
        self.assertContains(response, "le lancement sera bloqué")
        order = reverse("cutting:wizard_entry", args=[self.listed.pk])
        self.assertEqual(order in response.content.decode(), count["can_order"])
