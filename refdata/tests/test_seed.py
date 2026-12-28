"""Seed data against FS §5.5, §17.1, §18 and §19."""
import tempfile
from datetime import date
from decimal import Decimal as D

from django.contrib.auth.models import User
from django.core.files.storage import default_storage
from django.core.management import CommandError, call_command
from django.test import TestCase, override_settings

from cutting.planning import build_plan
from estimation.models import (ConsumptionRate, Machine, MachineProfile, UnitPrice)
from estimation.services import priced_total, run_estimate
from refdata import workbook
from refdata.models import (CanFormat, CuttingProduct, FormatPart, LayoutTemplate, RegisterItem,
                            Sheet, SourceDocument)

# product: pieces per sheet, utilization %, PSF code (workbook; tinplate END: generated)
EXPECTED = {
    "FP-52-73": (72, "98.72", "D02110111"), "FP-65-29": (52, "98.62", "D01110211"),
    "FP-73-101": (36, "98.70", "D04110411"), "FP-73-106": (36, "98.73", "D05110311"),
    "FP-99-110": (24, "98.78", "D06110511"), "DP-END-52": (182, "76.87", "D10123012"),
    "DP-END-65": (156, "86.76", "D11123112"), "DP-END-73": (110, "86.91", "D08123212"),
    "DP-END-99": (64, "86.61", "D12123312"), "DP-DRD-65": (48, "86.41", "D06110511"),
    "DP-DRD-83": (42, "86.80", "D04110411"), "DP-EOE-65": (132, "83.37", "D08112412"),
    "DP-EOE-70": (132, "83.48", "D09112432"),
}


class SeedTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.media = tempfile.TemporaryDirectory()
        cls.settings = override_settings(MEDIA_ROOT=cls.media.name)
        cls.settings.enable()
        try:
            super().setUpClass()
        except Exception:
            cls.settings.disable()
            raise

    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        cls.settings.disable()
        cls.media.cleanup()

    @classmethod
    def setUpTestData(cls):
        call_command("seed_data", verbosity=0)

    def test_counts_and_images(self):
        counts = [m.objects.count() for m in (Sheet, CuttingProduct, LayoutTemplate, CanFormat,
                                              RegisterItem, SourceDocument)]
        self.assertEqual(counts, [17, 13, 17, 7, 49, 19])
        for document in SourceDocument.objects.all():
            for field in (document.preview, document.file):
                if field:
                    self.assertTrue(default_storage.exists(field.name), field.name)

    def test_records_are_valid(self):
        for model in (SourceDocument, Sheet, CuttingProduct, LayoutTemplate, CanFormat,
                      FormatPart, RegisterItem, ConsumptionRate, UnitPrice, Machine,
                      MachineProfile):
            for record in model.objects.all():
                with self.subTest(model=model.__name__, pk=record.pk):
                    record.full_clean()

    def test_templates_reproduce_the_dataset(self):
        for template in LayoutTemplate.objects.select_related("product__cut_reference", "sheet"):
            count, utilization, code = EXPECTED[template.product.code]
            with self.subTest(template.product.code):
                built = build_plan(template.product, template.sheet, template.strategy,
                                   strict=True)
                self.assertEqual(built.plan.layout.count, count)
                self.assertLessEqual(abs(D(built.plan.utilization_pct)
                                         - D(utilization)), D("0.01"))
                line = workbook.line(template.product.code, template.sheet.internal_id)
                if line:
                    code = line["code"]
                    self.assertEqual(built.designation, line["designation"])
                    self.assertNotRegex(f"{template.product} {template.sheet}", r"(FP|DP|SH)-")
                else:  # the fourth character is the sheet nature
                    code = code[:3] + template.sheet.nature + code[4:]
                self.assertEqual(built.psf_code, code)

    def test_worked_estimate(self):  # TC-50, TC-51
        user = User.objects.create_user("planner")
        user.profile.role = "planner"
        user.profile.save()
        can = CanFormat.objects.get(name="73/70 × 101")
        estimate = run_estimate(user, name="Budget", demand=[
            {"month": date(2027, 1, 1), "can_format": can, "cans": 8_000_000,
             "sources": {"top": "bought"}}])
        lines = {(line.part, line.material): line for line in estimate.lines.all()}
        self.assertEqual(lines["body", "tinplate"].sheets, 225_000)
        self.assertEqual(lines["bottom", "tinplate"].sheets, 73_455)
        self.assertEqual(lines["", "copper_wire"].quantity, 10_824)
        self.assertLessEqual(abs(priced_total(estimate) - 123_319_674), 2)
        self.assertTrue(estimate.is_partial)
        hours = sorted(r["hours"] for r in estimate.resources)
        self.assertEqual(hours, sorted(["277.8", "125.0", "62.0", "19.7"]))
        self.assertFalse([w for w in estimate.warnings if w["code"] == "W-MACHINE"])

    def test_second_run_is_refused(self):
        with self.assertRaises(CommandError):
            call_command("seed_data", verbosity=0)
