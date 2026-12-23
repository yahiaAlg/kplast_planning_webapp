from django.contrib.auth.models import User
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse

from refdata.models import (CanFormat, CatalogueVersion, CuttingProduct, Sheet, SourceDocument)


class RefdataTemplateTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_data", verbosity=0)
        cls.admin = User.objects.create_superuser("boss", password="x")

    def test_every_page_renders(self):
        self.client.force_login(self.admin)
        pages = [(n, []) for n in (
            "version_list", "sheet_list", "sheet_create", "product_list", "product_create",
            "format_list", "format_create", "drawing_list", "drawing_create", "template_list",
            "template_create", "register_list", "register_create", "psf_builder", "psf_import")]
        for model, name in ((CatalogueVersion, "version"), (Sheet, "sheet"), (CuttingProduct, "product"),
                            (CanFormat, "format"), (SourceDocument, "drawing")):
            pk = model.objects.first().pk
            pages.append((f"{name}_detail", [pk]))
            if name != "version":
                pages.append((f"{name}_edit", [pk]))
        for name, args in pages:
            with self.subTest(name):
                self.assertEqual(self.client.get(reverse(f"refdata:{name}", args=args)).status_code, 200)
