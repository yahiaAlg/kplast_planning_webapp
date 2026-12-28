"""Declared-count notices on the article and order pages, and their actions (FS §6.5)."""
from django.urls import reverse

from core.tests.stubs import stub_templates
from cutting.tests.test_variant import OtherArticleCase
from refdata.models import LayoutVariant


@stub_templates("refdata/material_detail.html", "cutting/job_detail.html",
                "cutting/entry_variant.html", "403.html")
class CountActionViewTests(OtherArticleCase):
    def setUp(self):
        super().setUp()
        self.bundle = self.material()  # declares 32, the layout gives 36
        self.client.force_login(self.users["planner"])

    def notices(self, name, pk):
        return self.client.get(reverse(name, args=[pk])).context["notices"]

    def article(self):
        return self.notices("refdata:material_detail", self.bundle.pk)

    def variant(self, **data):
        url = reverse("cutting:entry_variant", args=[self.listed.pk, self.bundle.pk])
        return self.client.post(url, data)

    def test_variant_clears_the_notice_after_confirmation(self):
        job = self.order_on(self.bundle)
        for found, in (self.article(), self.notices("cutting:job_detail", job.pk)):
            self.assertEqual((found.declared, found.computed, found.entry),
                             (32, 36, self.listed))
        self.assertEqual(self.variant().status_code, 400)
        self.assertEqual(self.variant(t1="0").status_code, 400)
        self.assertEqual(self.variant(t1="2.6").context["error"].code, "E-DECLARED")
        response = self.variant(t1="3.5")
        self.assertEqual((response.status_code, response.context["error"].code),
                         (409, "E-CONFIRM"))
        self.assertFalse(LayoutVariant.objects.exists())
        self.assertRedirects(
            self.variant(t1="3.5", confirmed="on"),
            reverse("refdata:material_detail", args=[self.bundle.pk]),
            fetch_redirect_response=False)
        self.assertEqual(self.article(), [])

    def test_correct_the_declared_count(self):
        job = self.order_on(self.bundle)
        url = reverse("refdata:material_count", args=[self.bundle.pk])
        back = reverse("cutting:job_detail", args=[job.pk])
        self.assertEqual(self.client.post(url, {"declared_count": "36"}).status_code, 403)
        self.client.force_login(self.users["methods"])
        self.client.post(url, {"declared_count": "x"})
        self.assertEqual(len(self.article()), 1)  # refused
        response = self.client.post(url, {"declared_count": "36", "next": back})
        self.assertRedirects(response, back, fetch_redirect_response=False)
        self.assertEqual((self.article(), self.notices("cutting:job_detail", job.pk)), ([], []))

    def test_viewer_gets_no_notice_and_no_variant(self):
        self.client.force_login(self.users["viewer"])
        self.assertEqual(self.article(), [])
        self.assertEqual(self.variant(t1="3.5").status_code, 403)
