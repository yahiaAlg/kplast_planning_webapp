from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from core.models import AuditLog, CompanyInformation
from core.tests.stubs import stub_templates


@stub_templates("core/login.html", "core/company_form.html", "core/audit_log.html",
                "cutting/dashboard.html")
class CoreViewTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = User.objects.create_superuser("admin", password="Secret-pass-1")
        cls.viewer = User.objects.create_user("viewer", password="Secret-pass-1")

    def test_login_logout_and_safe_next(self):
        url = reverse("core:login")
        self.assertContains(self.client.get(url), "ok")
        data = {"username": "viewer", "password": "wrong", "next": "https://evil.example/"}
        self.assertEqual(self.client.post(url, data).status_code, 200)
        data["password"] = "Secret-pass-1"
        self.assertRedirects(self.client.post(url, data), reverse("cutting:dashboard"),
                             fetch_redirect_response=False)
        self.assertRedirects(self.client.post(reverse("core:logout")), url,
                             fetch_redirect_response=False)
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_theme(self):
        self.client.force_login(self.viewer)
        response = self.client.post(reverse("core:set_theme"),
                                    {"theme": "dark", "next": reverse("core:audit_log")})
        self.assertRedirects(response, reverse("core:audit_log"), fetch_redirect_response=False)
        page = self.client.get(reverse("cutting:dashboard"))
        self.assertEqual(page.context["theme"], "dark")

    def test_company_is_admin_only(self):
        url = reverse("core:company_information")
        self.client.force_login(self.viewer)
        self.assertEqual(self.client.get(url).status_code, 403)
        self.client.force_login(self.admin)
        data = {"legal_name": "SPA Test", "country": "Algérie", "vat_rate": "19",
                "vat_reduced_rate": "9"}
        self.assertRedirects(self.client.post(url, data), url, fetch_redirect_response=False)
        self.assertEqual(CompanyInformation.load().legal_name, "SPA Test")
        self.assertTrue(AuditLog.objects.filter(entity="core.CompanyInformation",
                                                user=self.admin).exists())
        self.assertEqual(self.client.get(reverse("core:company_logo")).status_code, 404)

    def test_audit_filters(self):
        self.client.force_login(self.viewer)
        page = self.client.get(reverse("core:audit_log"), {"entity": "auth.User"})
        entries = page.context["page_obj"].object_list
        self.assertTrue(entries)
        self.assertEqual({e.entity for e in entries}, {"auth.User"})
