"""Validation page with the shift preview, and variant validation (FS §5.8, §5.9, §6.5)."""
from decimal import Decimal as D

from django.urls import reverse

from core.tests.stubs import stub_templates
from cutting import entries
from cutting.tests import test_entries  # the module, so its tests are not collected twice
from cutting.tests.test_variant import TRIM, OtherArticleCase


@stub_templates("cutting/entry_validate.html", "403.html")
class ValidationViewTests(OtherArticleCase):
    publish_places = test_entries.ValidationTests.publish_places

    def setUp(self):
        super().setUp()
        self.client.force_login(self.users["methods"])

    def page(self, entry):
        return reverse("cutting:entry_validate", args=[entry.pk])

    def test_shift_is_shown_then_confirmed(self):
        self.publish_places(c15=1100, c17=1300)
        second = entries.validate_entry(
            self.users["methods"], self.save(self.body(sheet_length=D(1200))))  # takes 16
        entry = self.save(self.body(sheet_length=D(1150)))
        shown = self.client.get(self.page(entry)).context["validation"]
        self.assertEqual(shown.moves, (("16", "17"), ("17", "18")))
        self.assertEqual([e for e, _old, _new in shown.entries], [second])

        response = self.client.post(self.page(entry))  # not confirmed
        self.assertEqual((response.status_code, response.context["error"].code), (409, "E-SHIFT"))
        self.assertIsNotNone(response.context["validation"])

        response = self.client.post(self.page(entry), {"move": ["16:17", "17:18"]})
        self.assertRedirects(response, reverse("cutting:entry_detail", args=[entry.pk]),
                             fetch_redirect_response=False)
        entry.refresh_from_db()
        self.assertEqual((entry.status, entry.article_code), ("active", "D16110311"))

        response = self.client.get(self.page(entry))
        self.assertEqual((response.status_code, response.context["validation"]), (409, None))

    def test_only_methods_and_admin_validate(self):
        entry = self.save(self.body())
        self.client.force_login(self.users["planner"])
        self.assertEqual(self.client.get(self.page(entry)).status_code, 403)
        self.assertEqual(self.client.post(self.page(entry)).status_code, 403)

    def test_variant(self):
        variant = entries.save_variant(
            self.users["planner"], self.listed, self.material(), TRIM, confirmed=True)
        url = reverse("cutting:variant_validate", args=[variant.pk])
        self.client.force_login(self.users["planner"])
        self.assertEqual(self.client.post(url).status_code, 403)
        self.client.force_login(self.users["methods"])
        for _twice in range(2):  # the second is refused with a message
            response = self.client.post(url)
            self.assertRedirects(
                response, reverse("cutting:entry_detail", args=[self.listed.pk]),
                fetch_redirect_response=False)
        variant.template.refresh_from_db()
        self.assertEqual(variant.template.status, "active")
