import json
import xml.etree.ElementTree as ET
from decimal import Decimal as D

from django.urls import reverse
from django.test import TestCase

from core.models import AuditLog
from core.tests.stubs import stub_templates
from cutting.tests import test_services

PRINTS = ("plan_print", "summary_print", "comparison_print", "trail_print")


@stub_templates(*[f"cutting/{n}.html" for n in PRINTS], "refdata/register_print.html")
class OutputTests(TestCase):
    setUpTestData = classmethod(test_services.WorkflowTests.setUpTestData.__func__)
    calculated = test_services.WorkflowTests.calculated
    act = test_services.WorkflowTests.act

    def setUp(self):
        self.job = self.calculated()
        self.client.force_login(self.users["viewer"])

    def get(self, name):
        response = self.client.get(reverse(f"cutting:{name}", args=[self.job.pk, 1]))
        self.assertEqual(response.status_code, 200, name)
        return response

    def test_svg_has_one_element_per_blank(self):  # TC-30
        root = ET.fromstring(self.get("plan_svg").content)
        blanks = [e for e in root.iter() if e.get("class") == "blank"]
        self.assertEqual(len(blanks), 156)

    def test_outputs_ignore_later_record_changes(self):  # TC-40, NFR-03
        before = [self.get(n).content for n in ("plan_svg", "summary_csv", "trail_json")]
        self.sheet.thickness = D("0.3")
        self.sheet.save()
        self.assertEqual(
            before, [self.get(n).content for n in ("plan_svg", "summary_csv", "trail_json")])
        self.assertIn("D11123112", before[1].decode("utf-8-sig"))
        self.assertEqual(json.loads(before[2])["trail"][0]["result"], "81.600")

    def test_print_pages_and_audit(self):
        for name in PRINTS:
            self.get(name)
        self.assertEqual(AuditLog.objects.filter(action__startswith="export_").count(), 4)

    def test_catalogue_exports(self):
        for name in ("sheet_csv", "product_csv", "psf_csv", "register_csv", "register_print"):
            response = self.client.get(reverse(f"refdata:{name}"))
            self.assertEqual(response.status_code, 200, name)
        self.assertEqual(AuditLog.objects.filter(action__startswith="export_").count(), 5)
