"""Notices, popups and the live check with the real templates (step 8)."""
from django.urls import reverse

from cutting.tests import test_notices  # the module, so its tests are not collected twice
from cutting.tests.test_variant import OtherArticleCase
from cutting.tests.test_wizard import NEW_BODY, QUANTITY

Case = test_notices.CodeNoticeTests


class CodeNoticeScreenTests(OtherArticleCase):
    validate, preview, publish_places = Case.validate, Case.preview, Case.publish_places
    setUp, shift = Case.setUp, Case.shift

    def test_order_list_and_entry_show_the_notice_and_its_buttons(self):
        job = self.order(self.moved)
        self.shift()
        self.client.force_login(self.users["planner"])
        self.assertContains(self.client.get(reverse("cutting:job_list")), "Code modifié")
        response = self.client.get(reverse("cutting:job_detail", args=[job.pk]))
        for text in (reverse("cutting:job_code", args=[job.pk]), 'value="update"',
                     'value="keep"', 'name="lock_version"'):
            self.assertContains(response, text)
        self.assertContains(self.client.get(reverse("cutting:entry_list")), "Code modifié")
        response = self.client.get(reverse("cutting:entry_detail", args=[self.moved.pk]))
        self.assertContains(response, reverse("cutting:entry_keep_code", args=[self.moved.pk]))


class CountNoticeScreenTests(OtherArticleCase):
    def test_order_and_article_offer_the_actions_of_the_role(self):
        bundle = self.material()  # declares 32, the layout gives 36
        job = self.order_on(bundle)
        count = reverse("refdata:material_count", args=[bundle.pk])
        variant = reverse("cutting:entry_variant", args=[self.listed.pk, bundle.pk])
        pages = (reverse("cutting:job_detail", args=[job.pk]),
                 reverse("refdata:material_detail", args=[bundle.pk]))
        for user, may_correct in (("planner", False), ("methods", True)):
            self.client.force_login(self.users[user])
            for url in pages:
                response = self.client.get(url)
                self.assertContains(response, variant)
                (self.assertContains if may_correct else self.assertNotContains)(response, count)


class PopupTests(OtherArticleCase):
    def test_new_codification_is_a_popup_and_step_two_checks_live(self):
        self.client.force_login(self.users["planner"])
        material = self.listed.sheet.raw_material
        self.client.post(reverse("cutting:wizard_material"), {"material": material.pk})
        response = self.client.get(reverse("cutting:wizard_dimensions"))
        for text in (reverse("calc_api:psf_check"), f'data-material="{material.pk}"',
                     "js/codecheck.js"):
            self.assertContains(response, text)
        self.client.post(reverse("cutting:wizard_dimensions"), NEW_BODY)
        self.client.post(reverse("cutting:wizard_check"), {"action": "keep"})
        self.client.post(reverse("cutting:wizard_quantity"), QUANTITY)
        response = self.client.get(reverse("cutting:wizard_confirm"))
        for text in ("data-popup", "js/popup.js", "data-default"):
            self.assertContains(response, text)
