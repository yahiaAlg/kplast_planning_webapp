from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from core.models import Profile
from core.tests.stubs import stub_templates
from refdata.models import RawMaterial

COIL = {"supply_form": "coil", "nature": "1", "thickness": "0.17", "width": "900"}
BUNDLE = {**COIL, "supply_form": "bundle", "sheet_length": "800", "profile": "rect"}


def user(name, role):
    account = User.objects.create_user(name)
    account.profile.role = role
    account.profile.save()
    return account


@stub_templates(*[f"refdata/material_{n}.html" for n in ("list", "form", "detail")], "403.html")
class MaterialViewTests(TestCase):
    def setUp(self):
        self.methods = user("methods", Profile.Role.METHODS)
        self.planner = user("planner", Profile.Role.PLANNER)
        self.client.force_login(self.planner)

    def url(self, name, *args):
        return reverse(f"refdata:material_{name}", args=args)

    def create(self, data, query=""):
        return self.client.post(self.url("create") + query, data)

    def status(self, material, action):
        response = self.client.post(self.url("status", material.pk), {"action": action})
        material.refresh_from_db()
        return response

    def test_coil_drops_bundle_fields_and_duplicate_needs_confirmation(self):
        response = self.create({**COIL, "sheet_length": "800", "profile": "rect"})
        material = RawMaterial.objects.get()
        self.assertRedirects(response, self.url("detail", material.pk))
        self.assertEqual((material.status, material.sheet_length, material.profile),
                         ("draft", None, ""))
        response = self.create(COIL)
        self.assertEqual(response.context["form"].duplicate, material)
        self.assertEqual(RawMaterial.objects.count(), 1)
        self.create({**COIL, "confirm_duplicate": "on"})
        self.assertEqual(RawMaterial.objects.count(), 2)

    def test_article_code_is_unique(self):
        self.create({**COIL, "article_code": "A1"})
        response = self.create({**COIL, "width": "700", "article_code": " A1 "})
        self.assertIn("article_code", response.context["form"].errors)

    def test_return_to_the_guided_order(self):
        response = self.create(COIL, "?next=wizard")
        self.assertRedirects(
            response, f"{reverse('cutting:wizard_material')}?material={RawMaterial.objects.get().pk}",
            fetch_redirect_response=False)

    def test_bundles_get_their_sheet_and_keep_their_size(self):
        self.create(BUNDLE)
        self.create({**BUNDLE, "profile": "scroll", "scroll_depth": "5", "sheet_length": "810"})
        self.assertEqual([m.sheets.count() for m in RawMaterial.objects.all()], [1, 1])
        material = RawMaterial.objects.get(profile="rect")
        self.client.force_login(self.methods)
        self.client.post(self.url("edit", material.pk),
                         {**BUNDLE, "width": "950", "description": "note"})
        material.refresh_from_db()
        self.assertEqual((material.width, material.description), (900, "note"))

    def test_roles_and_status(self):
        self.create(BUNDLE)
        material = RawMaterial.objects.get()
        self.assertEqual(self.client.get(self.url("edit", material.pk)).status_code, 403)
        self.assertEqual(self.status(material, "validate").status_code, 403)
        self.assertEqual(self.status(material, "archive").status_code, 403)
        self.client.force_login(self.methods)
        self.status(material, "validate")
        self.assertEqual((material.status, material.sheets.get().status), ("active", "active"))
        self.status(material, "archive")
        self.assertEqual(material.status, "archived")
        self.status(material, "restore")
        self.assertEqual(material.status, "draft")
        self.client.force_login(user("viewer", Profile.Role.VIEWER))
        self.assertEqual(self.client.get(self.url("create")).status_code, 403)
        self.assertEqual(self.client.get(self.url("detail", material.pk)).status_code, 200)

    def test_list_filters(self):
        self.create({**COIL, "article_code": "A1"})
        self.create(BUNDLE)
        for query, expected in (({"q": "a1"}, 1), ({"supply_form": "bundle"}, 1),
                                ({"width": "900"}, 2), ({"status": "active"}, 0)):
            with self.subTest(query):
                response = self.client.get(self.url("list"), query)
                self.assertEqual(len(response.context["page_obj"]), expected)
