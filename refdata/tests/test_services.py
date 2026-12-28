"""Raw material registration (FS §3, §6.3; TC-60, TC-61, TC-74, TC-83)."""
import tempfile
from decimal import Decimal as D

from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.test import TestCase, override_settings

from core.errors import ServiceError
from core.models import AuditLog
from refdata.models import RawMaterial, Sheet
from refdata.services import duplicates, register_material, validate_material

COIL = {"supply_form": "coil", "nature": "1", "grade": "TH550", "thickness": D("0.15"),
        "width": D("930")}
BUNDLE = {"supply_form": "bundle", "nature": "1", "grade": "TH550", "thickness": D("0.16"),
          "width": D("952"), "sheet_length": D("926"), "profile": "rect"}


class RawMaterialServiceTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        with tempfile.TemporaryDirectory() as media, override_settings(MEDIA_ROOT=media):
            call_command("seed_data", verbosity=0)
        cls.users = {}
        for role in ("planner", "methods", "operator", "manager", "purchasing", "viewer"):
            user = User.objects.create_user(role)
            user.profile.role = role
            user.profile.save()
            cls.users[role] = user

    def refused(self, code, field="", user="planner", **fields):
        with self.assertRaises(ServiceError) as caught:
            register_material(self.users[user], **fields)
        self.assertEqual((caught.exception.code, caught.exception.field), (code, field))

    def test_planner_registers_a_coil(self):  # TC-60, TC-83
        material = register_material(self.users["planner"], **COIL)
        self.assertEqual(
            (material.designation, material.hs_code, material.status, material.article_code),
            ("Fer Blanc Nu B 0,15x930mm", "7210121000", "draft", ""))
        self.assertEqual(material.created_by, self.users["planner"])
        self.assertFalse(material.sheets.exists())  # a coil sheet comes with the dimensioning
        self.assertIn("Fer Blanc Nu B 0,15x930mm", str(material))
        register_material(self.users["planner"], **{**COIL, "width": D("931")})  # no code either
        self.assertTrue(AuditLog.objects.filter(entity="refdata.RawMaterial", action="create",
                                                entity_id=str(material.pk)).exists())

    def test_roles(self):
        for role in ("operator", "manager", "purchasing", "viewer"):
            self.refused("E-ROLE", user=role, **COIL)
        with self.assertRaises(TypeError):
            register_material(self.users["planner"], status="active", **COIL)

    def test_article_code_is_unique(self):  # TC-61
        register_material(self.users["methods"], article_code="MP-1", **COIL)
        self.refused("E-DUPLICATE-CODE", "article_code", article_code=" MP-1 ",
                     **{**COIL, "width": D("931")})

    def test_identical_article_needs_confirmation(self):
        twin = {**COIL, "width": D("926")}  # the seeded Ø52 coil
        self.refused("E-DUPLICATE", **twin)
        material = register_material(self.users["planner"], confirm_duplicate=True, **twin)
        self.assertEqual(duplicates(material).count(), 1)
        register_material(self.users["planner"], **{**twin, "grade": "TH415"})

    def test_bundle_needs_a_length_and_gets_its_sheet(self):  # TC-74
        self.refused("E-INPUT", "sheet_length", **{**BUNDLE, "sheet_length": None})
        material = register_material(self.users["planner"], **BUNDLE)
        sheet = material.sheets.get()
        self.assertEqual((sheet.width, sheet.length, sheet.status), (D(952), D(926), "draft"))
        self.assertEqual(sheet.dimension_code.code, "04")  # same size as SH-B101
        self.assertEqual(str(sheet), "Fer Blanc Nu F 0,16x952x926mm")

    def test_scroll_bundle(self):
        material = register_material(
            self.users["methods"], **{**BUNDLE, "profile": "scroll", "scroll_depth": D("40"),
                                      "width": D("700"), "sheet_length": D("800")})
        sheet = material.sheets.get()
        self.assertEqual((sheet.height, sheet.mean_width, sheet.scroll_depth, sheet.width),
                         (D(700), D(800), D(40), None))
        self.assertIsNone(sheet.dimension_code)

    def test_validation(self):
        material = register_material(self.users["planner"], **BUNDLE)
        with self.assertRaises(ServiceError):
            validate_material(self.users["planner"], material)
        self.assertEqual(validate_material(self.users["methods"], material).status, "active")
        self.assertEqual(material.sheets.get().status, "active")
        with self.assertRaises(ServiceError):
            validate_material(self.users["methods"], material)

    def test_sheet_and_article_stay_consistent(self):  # BR-24
        material = register_material(self.users["planner"], **BUNDLE)
        sheet = material.sheets.get()
        sheet.length = D("900")
        with self.assertRaises(ValidationError):
            sheet.full_clean()
        coil_sheet = Sheet.objects.get(internal_id="SH-O65")  # coil with margins
        coil_sheet.full_clean()
        coil_sheet.thickness = D("0.19")
        with self.assertRaises(ValidationError):
            coil_sheet.full_clean()
        article = RawMaterial.objects.get(pk=material.pk)
        article.description = "text"
        article.full_clean()
        article.width = D("950")
        with self.assertRaises(ValidationError):
            article.full_clean()
