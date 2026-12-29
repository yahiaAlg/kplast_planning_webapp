"""Value lists, quick add and gear (update 3.4)."""
from django.contrib.auth.models import User
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse

from core.models import Profile
from core.quick import REGISTRY
from refdata import lists
from refdata.models import CatalogueVersion, ListValue, RawMaterial, Sheet
from refdata.specs import published_catalogue


class ListQuickTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_data", verbosity=0)
        cls.admin = User.objects.create_superuser("admin", password="x")

    def setUp(self):
        self.client.force_login(self.admin)

    def add(self, name, **data):
        return self.client.post(reverse("core:quick_add", args=[f"list:{name}"]),
                                {"order": 10, **data})

    def sheet(self, **changes):
        data = {"internal_id": "SH-NEW", "nature": "1", "thickness": "0.2", "profile": "rect",
                "width": "700", "length": "800", "rolling_direction": "", "status": "draft"}
        return self.client.post(reverse("refdata:sheet_create"), {**data, **changes})

    def test_added_nature_reaches_the_code_and_designation(self):
        response = self.add("nature", code="3", label="Fer noir", base="2")
        self.assertEqual(response.json()["value"], "3")
        self.assertIn(('3', "Fer noir"), lists.nature_choices())
        self.assertEqual(lists.base("nature", "3"), "2")
        self.assertEqual(published_catalogue()[1].natures["3"], "Fer noir")
        material = RawMaterial.objects.create(
            supply_form="coil", nature="3", thickness="0.2", width="900")
        self.assertTrue(material.designation.startswith("Fer noir Nu B"))
        self.assertEqual(material.get_nature_display(), "Fer noir")
        self.assertEqual(material.hs_code, "")

    def test_added_profile_and_direction_are_calculated_as_their_base(self):
        profile = self.add("profile", code="zz2", label="Zig-zag fin", base="scroll").json()
        self.assertEqual(profile["attrs"], {"data-base": "scroll"})
        way = self.add("direction", code="diag", label="Croisé", base="width").json()
        response = self.sheet(profile=profile["value"], width="", length="", height="700",
                              mean_width="800", rolling_direction=way["value"])
        self.assertEqual(response.status_code, 302, getattr(response, "context", None))
        sheet = Sheet.objects.get(internal_id="SH-NEW")
        self.assertEqual((sheet.profile, sheet.rolling_direction), ("scroll", "width"))
        self.assertEqual(sheet.get_profile_display(), "Zig-zag fin")
        self.assertEqual(sheet.get_rolling_direction_display(), "Croisé")
        edit = self.client.get(reverse("refdata:sheet_edit", args=[sheet.pk]))
        self.assertEqual(edit.context["form"]["profile"].value(), profile["value"])

    def test_refusals(self):
        self.assertEqual(self.add("nature", code="1", label="x", base="1").status_code, 400)
        self.assertEqual(self.add("profile", code="rect", label="x", base="rect").status_code, 400)
        self.assertEqual(self.sheet(nature="7").status_code, 200)  # form shown again
        self.assertFalse(Sheet.objects.filter(internal_id="SH-NEW").exists())

    def test_used_value_keeps_code_and_base_and_can_be_archived(self):
        self.add("nature", code="4", label="Alu", base="1")
        value = ListValue.objects.get(code="4")
        RawMaterial.objects.create(supply_form="coil", nature="4", thickness="0.2", width="900")
        url = reverse("refdata:list_value_edit", args=[value.pk])
        self.client.post(url, {"code": "5", "label": "Aluminium", "base": "2", "order": 1})
        value.refresh_from_db()
        self.assertEqual((value.code, value.base, value.label), ("4", "1", "Aluminium"))
        self.client.post(reverse("refdata:list_value_status", args=[value.pk]),
                         {"action": "archive"})
        self.assertNotIn("4", dict(lists.nature_choices()))
        self.assertEqual(lists.label("nature", "4"), "Aluminium")

    def test_every_popup_and_list_page_opens(self):
        for key, spec in REGISTRY.items():
            with self.subTest(key):
                self.assertEqual(self.client.get(spec.page()).status_code, 200)
                if spec.form:
                    response = self.client.get(reverse("core:quick_add", args=[key]))
                    self.assertContains(response, "<form")
        for name in lists.TITLES:
            self.assertContains(self.client.get(reverse("refdata:list_values", args=[name])),
                                "Intégrée")

    def test_buttons_on_the_sheet_form(self):
        page = self.client.get(reverse("refdata:sheet_create")).content.decode()
        for key in ("list:nature", "list:profile", "list:direction", "refdata.sourcedocument",
                    "refdata.dimensioncode"):
            self.assertIn(reverse("core:quick_add", args=[key]), page)
        self.assertNotIn("data-quick", self.client.get(
            reverse("refdata:sheet_list")).content.decode())

    def test_rights(self):
        user = User.objects.create_user("v")
        Profile.objects.filter(user=user).update(role="viewer")
        self.client.force_login(User.objects.get(pk=user.pk))
        self.assertEqual(self.add("nature", code="3", label="x", base="1").status_code, 403)
        methods = User.objects.create_user("m")
        Profile.objects.filter(user=methods).update(role="methods")
        self.client.force_login(User.objects.get(pk=methods.pk))
        self.assertTrue(CatalogueVersion.objects.filter(published_at__isnull=False).exists())
        self.assertEqual(self.client.get(reverse(
            "core:quick_add", args=["refdata.dimensioncode"])).status_code, 403)

    def test_quick_add_of_a_record_returns_the_option(self):
        response = self.client.post(reverse("core:quick_add", args=["refdata.sourcedocument"]),
                                    {"number": "P-9", "title": "Essai", "status": "draft"})
        self.assertIn("P-9", response.json()["label"])
        response = self.client.post(reverse("core:quick_add", args=["refdata.rawmaterial"]),
                                    {"supply_form": "coil", "nature": "1", "thickness": "0.31",
                                     "width": "911"})
        self.assertIn("911", response.json()["label"])
