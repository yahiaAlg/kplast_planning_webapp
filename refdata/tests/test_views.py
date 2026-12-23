import json

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from core.tests.stubs import stub_templates
from refdata.models import CanFormat, CatalogueVersion, CutReference, DimensionCode

PAGES = ["form", "format_form", "psf_builder", "version_list", "version_detail"] + [
    f"{n}_list" for n in ("sheet", "product", "format", "drawing", "template", "register")]


@stub_templates(*[f"refdata/{n}.html" for n in PAGES], "403.html")
class RefdataViewTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_superuser("admin", password="x")
        self.client.force_login(self.admin)
        self.version = CatalogueVersion.objects.create(number=1)
        DimensionCode.objects.create(version=self.version, code="04", label="52x73")
        CutReference.objects.create(version=self.version, ref_type="1", cut="03", label_fr="Ø73")

    def url(self, name, *args):
        return reverse(f"refdata:{name}", args=args)

    def publish(self):
        self.client.post(self.url("version_publish", self.version.pk))
        self.version.refresh_from_db()

    def api(self, name, **data):
        return self.client.post(reverse(f"psf_api:{name}"), json.dumps(data),
                                content_type="application/json")

    def test_pages_render(self):
        for name in ("version_list", "sheet_list", "sheet_create", "product_list",
                     "product_create", "format_list", "format_create", "drawing_list",
                     "drawing_create", "template_list", "template_create", "register_list",
                     "register_create", "psf_builder"):
            with self.subTest(name):
                self.assertEqual(self.client.get(self.url(name)).status_code, 200)
        self.assertEqual(
            self.client.get(self.url("version_detail", self.version.pk)).status_code, 200)

    def test_viewer_reads_but_cannot_edit(self):
        self.client.force_login(User.objects.create_user("v"))
        self.assertEqual(self.client.get(self.url("sheet_list")).status_code, 200)
        self.assertEqual(self.client.get(self.url("sheet_create")).status_code, 403)
        self.assertEqual(self.client.post(self.url("version_list"), {"number": 2}).status_code, 403)

    def test_published_version_is_read_only(self):
        self.publish()
        self.assertIsNotNone(self.version.published_at)
        methods = User.objects.create_user("m")
        methods.profile.role = "methods"
        methods.profile.save()
        self.client.force_login(methods)
        response = self.client.post(self.url("dimension_create", self.version.pk),
                                    {"version": self.version.pk, "code": "05", "label": "x"})
        self.assertEqual(response.status_code, 302)
        self.assertEqual(DimensionCode.objects.count(), 1)

    def test_format_saved_with_parts(self):
        data = {"name": "F", "type": "3P", "status": "draft", "parts-TOTAL_FORMS": 1,
                "parts-INITIAL_FORMS": 0, "parts-0-role": "top", "parts-0-source": "bought",
                "parts-0-diameter": "73"}
        response = self.client.post(self.url("format_create"), data)
        self.assertEqual(response.status_code, 302)
        self.assertEqual(CanFormat.objects.get().parts.count(), 1)

    def test_psf_api(self):
        fields = {"dimension": "04", "nature": "1", "ref_type": "1", "cut": "03",
                  "execution": "1"}
        self.assertIsNone(self.api("psf_generate", **fields).json()["code"])
        self.publish()
        self.assertEqual(self.api("psf_generate", **fields).json()["code"], "D04110311")
        bad = self.api("psf_parse", code="d04110411").json()
        self.assertFalse(bad["valid"])
        self.assertEqual([s["name"] for s in bad["segments"] if not s["valid"]], ["cut"])
        self.assertEqual(self.api("psf_parse").status_code, 400)
