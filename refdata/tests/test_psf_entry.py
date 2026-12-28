"""PSF entries, former codes and layout variants (FS §5.6, §5.9, §6.5)."""
import tempfile
from decimal import Decimal as D

from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.db import IntegrityError, transaction
from django.test import TestCase, override_settings

from core import records
from refdata import workbook
from refdata.models import (CatalogueVersion, CuttingProduct, DimensionCode, FormerCode,
                            LayoutTemplate, PsfEntry, Sheet)


class PsfEntryTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        with tempfile.TemporaryDirectory() as media, override_settings(MEDIA_ROOT=media):
            call_command("seed_data", verbosity=0)
        PsfEntry.objects.all().delete()  # these tests build their own

    def entry(self, product="FP-73-101", sheet="SH-B101", **extra):
        line = workbook.line(product, sheet)
        return PsfEntry(article_code=line["code"], designation=line["designation"],
                        product=CuttingProduct.objects.get(code=product),
                        sheet=Sheet.objects.get(internal_id=sheet), **extra)

    def test_workbook_lines_are_distinct_entries(self):
        for line in workbook.LINES:
            entry = self.entry(line["product"], line["sheet"])
            entry.full_clean()
            entry.save()
        self.assertEqual(PsfEntry.objects.values("fingerprint").distinct().count(), 13)
        self.assertEqual(PsfEntry.objects.first().raw_material.sheets.count(), 1)

    def test_same_dimensions_once_unless_archived(self):  # BR-17
        first = self.entry()
        first.save()
        with self.assertRaises(ValidationError):
            self.entry().full_clean()
        with self.assertRaises(IntegrityError), transaction.atomic():
            self.entry().save()
        first.status = "archived"
        first.save()
        self.entry().save()  # a correction replaces the archived one

    def test_fingerprint_follows_sheet_and_product(self):
        short, tall = self.entry(), self.entry("FP-73-106", "SH-B106")
        short.save()
        tall.save()
        before = short.fingerprint
        short.sheet.length = D("927")
        short.sheet.save()
        short.refresh_from_db()
        self.assertNotEqual(short.fingerprint, before)
        product, other = short.product, tall.product
        # Same sheet and same flan as the other entry: refused on the product form.
        other_sheet = tall.sheet
        short.sheet.width, short.sheet.length = other_sheet.width, other_sheet.length
        short.sheet.save()
        for name in ("welding_height", "blank_length", "can_height", "diameter"):
            setattr(product, name, getattr(other, name))
        with self.assertRaises(ValidationError):
            product.full_clean()

    def test_template_must_belong_to_the_entry(self):
        wrong = LayoutTemplate.objects.get(product__code="FP-73-106")
        with self.assertRaises(ValidationError):
            self.entry(template=wrong).full_clean()

    def test_dimension_codes_run_to_99(self):
        version = CatalogueVersion.objects.create(number=2)
        for code, valid in (("21", True), ("99", True), ("00", False)):
            with self.subTest(code):
                row = DimensionCode(version=version, code=code, label="x")
                if valid:
                    row.full_clean()
                else:
                    with self.assertRaises(ValidationError):
                        row.full_clean()

    def test_admin_deletion_reaches_only_known_records(self):
        entry = self.entry()
        entry.save()
        FormerCode.objects.create(entry=entry, code="D15110311",
                                  catalogue_version=CatalogueVersion.objects.get(number=1))
        self.assertIsNone(records.approval_label(entry))
        records.delete(entry.sheet.raw_material)  # the sheet stays, detached
        self.assertIsNone(Sheet.objects.get(pk=entry.sheet_id).raw_material)
        sheet = Sheet.objects.get(internal_id="SH-B101")
        records.collect(sheet).groups()  # the confirmation page names every record
        records.delete(sheet)
        self.assertFalse(PsfEntry.objects.exists() or FormerCode.objects.exists())
