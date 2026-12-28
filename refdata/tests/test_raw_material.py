"""Raw material articles and coil margins (FS §6.3, §6.4, §6.6)."""
from decimal import Decimal as D

from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.test import TestCase

from refdata import workbook
from refdata.models import RawMaterial, Sheet


def coil(**extra):
    values = {"supply_form": "coil", "nature": "1", "grade": "TH550",
              "thickness": D("0.16"), "width": D("962"), **extra}
    return RawMaterial.objects.create(**values)


def bundle(**extra):
    values = {"supply_form": "bundle", "nature": "1", "thickness": D("0.16"),
              "width": D("952"), "sheet_length": D("926"), "profile": "rect", **extra}
    return RawMaterial(**values)


class RawMaterialTests(TestCase):
    def test_generated_fields(self):
        material = coil()
        self.assertEqual(material.designation, "Fer Blanc Nu B 0,16x962mm")
        self.assertEqual(material.hs_code, "7210121000")
        material.width = D("950")
        material.save(update_fields=["width"])
        material.refresh_from_db()
        self.assertEqual(material.designation, "Fer Blanc Nu B 0,16x950mm")

    def test_temper_shown_only_for_twins(self):
        first = coil()
        self.assertNotIn("TH550", str(first))
        second = coil(grade="TH580")
        self.assertIn("TH550", str(first))
        self.assertIn("TH580", str(second))

    def test_article_code_unique_when_given(self):
        coil()
        coil()  # several blank codes
        coil(article_code="A-1")
        with self.assertRaises(IntegrityError), transaction.atomic():
            coil(article_code="A-1")

    def test_bundle_needs_a_length(self):
        with self.assertRaises(ValidationError):
            bundle(sheet_length=None).full_clean()
        with self.assertRaises(IntegrityError), transaction.atomic():
            bundle(sheet_length=None).save()
        material = bundle()
        material.full_clean()
        material.save()
        self.assertEqual(material.designation, "Fer Blanc Nu F 0,16x952x926mm")

    def test_bundle_fields_refused_on_a_coil(self):
        with self.assertRaises(ValidationError) as caught:
            RawMaterial(supply_form="coil", nature="1", thickness=D("0.16"), width=D("962"),
                        sheet_length=D("926")).full_clean()
        self.assertIn("sheet_length", caught.exception.message_dict)

    def test_sheet_margins(self):
        material = coil()
        sheet = Sheet(internal_id="T-1", nature="1", thickness=D("0.16"), profile="rect",
                      width=D("952"), length=D("926"), raw_material=material,
                      margin_mode="each", margin_left=D("4"), margin_right=D("6"))
        sheet.full_clean()
        for changes in ({"margin_right": D("958")}, {"margin_mode": "none"},
                        {"margin_mode": "both"}, {"raw_material": None}):
            with self.subTest(changes):
                saved = {k: getattr(sheet, k) for k in changes}
                for key, value in changes.items():
                    setattr(sheet, key, value)
                with self.assertRaises(ValidationError):
                    sheet.full_clean()
                for key, value in saved.items():
                    setattr(sheet, key, value)


class WorkbookDesignationTests(TestCase):  # TC-84
    def test_generated_designations_match_the_workbook(self):
        for line in workbook.LINES:
            nature = "2" if line["raw"].startswith("Fer ECCS") else "1"
            thickness, width = line["raw"].split()[-1].removesuffix("mm").split("x")
            with self.subTest(line["raw"]):
                material = RawMaterial(supply_form="coil", nature=nature,
                                       thickness=D(thickness.replace(",", ".")), width=D(width))
                self.assertEqual(material.make_designation(), line["raw"])
