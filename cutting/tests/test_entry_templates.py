"""Saved entry, raw material and unblock screens with the real templates (step 7d)."""
from django.urls import reverse

from cutting.tests.test_variant import OtherArticleCase
from cutting.tests.test_wizard import NEW_BODY


class EntryScreenTests(OtherArticleCase):
    def page(self, user, name, *args, **query):
        self.client.force_login(self.users[user])
        response = self.client.get(reverse(name, args=args), query)
        self.assertEqual(response.status_code, 200)
        return response.content.decode()

    def test_entry_pages_offer_the_actions_of_the_role(self):
        pk = self.listed.pk
        correct = reverse("cutting:entry_correct", args=[pk])
        order = reverse("cutting:wizard_entry", args=[pk])
        self.assertIn(reverse("cutting:entry_detail", args=[pk]),
                      self.page("viewer", "cutting:entry_list"))
        page = self.page("viewer", "cutting:entry_detail", pk)
        self.assertNotIn(correct, page)
        self.assertNotIn(order, page)
        page = self.page("methods", "cutting:entry_detail", pk)
        self.assertIn(correct, page)
        self.assertIn('data-name="flan_height"', self.page("methods", "cutting:entry_correct", pk))

    def test_correction_asks_to_confirm_then_validation_is_shown(self):
        self.client.force_login(self.users["methods"])
        url = reverse("cutting:entry_correct", args=[self.listed.pk])
        response = self.client.post(url, NEW_BODY)
        self.assertContains(response, 'name="confirmed"', status_code=response.status_code)
        response = self.client.post(url, {**NEW_BODY, "confirmed": "on"})
        self.assertEqual(response.status_code, 302)
        new = self.listed.__class__.objects.latest("pk")
        page = self.page("methods", "cutting:entry_validate", new.pk)
        self.assertIn("Confirmer la validation", page)

    def test_variant_form_and_raw_material_pages(self):
        material = self.material()
        page = self.page("planner", "cutting:entry_variant", self.listed.pk, material.pk)
        self.assertIn('name="margin_side"', page)
        self.assertNotIn('name="confirmed"', page)
        url = reverse("cutting:entry_variant", args=[self.listed.pk, material.pk])
        response = self.client.post(url, {"t1": "20"})  # 8 x 4 = the declared 32
        self.assertContains(response, 'name="confirmed"', status_code=response.status_code)
        self.assertEqual(self.client.post(url, {"t1": "20", "confirmed": "on"}).status_code, 302)
        detail = reverse("refdata:material_detail", args=[material.pk])
        self.assertIn(detail, self.page("viewer", "refdata:material_list"))
        count = reverse("cutting:wizard_bundle", args=[material.pk])
        self.assertIn(count, self.page("planner", "refdata:material_detail", material.pk))
        self.assertNotIn(count, self.page("viewer", "refdata:material_detail", material.pk))
