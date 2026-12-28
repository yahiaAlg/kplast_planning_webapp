"""TC-73: the thirteen products carry the workbook code and designation on the drop-down, job
page, title block, prints and CSV, and no internal key shows."""
import re
import tempfile
from html import unescape

from django.contrib.auth.models import User
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse

from cutting import services
from refdata import workbook
from refdata.models import CuttingProduct, LayoutTemplate, Sheet

KEY = re.compile(r"(?<![\w-])(FP|DP|SH)-[\w-]+")


def seen(response):
    """The text a person reads: no scripts, styles, tags or attribute values."""
    text = response.content.decode("utf-8-sig")
    if "html" in response["Content-Type"]:
        text = re.sub(r"(?s)<(script|style)\b.*?</\1>", " ", text)
        text = unescape(re.sub(r"<[^>]*>", " ", text))
    return " ".join(text.split())


class WorkbookNameTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        with tempfile.TemporaryDirectory() as media, override_settings(MEDIA_ROOT=media):
            call_command("seed_data", verbosity=0)
        cls.admin = User.objects.create_superuser("admin", password="x")

    def page(self, name, *args):
        response = self.client.get(reverse(name, args=args))
        self.assertEqual(response.status_code, 200, name)
        text = seen(response)
        self.assertIsNone(KEY.search(text), f"{name}: {KEY.search(text)}")
        return text

    def test_tc73_thirteen_products(self):
        self.client.force_login(self.admin)
        self.assertEqual(len(workbook.LINES), 13)
        choices = self.page("cutting:job_create")
        for line in workbook.LINES:
            label = " ".join(f"{line['code']} — {line['designation']}".split())
            with self.subTest(line["product"]):
                self.assertIn(label, choices)
                product = CuttingProduct.objects.get(code=line["product"])
                sheet = Sheet.objects.get(internal_id=line["sheet"])
                strategy = LayoutTemplate.objects.filter(
                    product=product, sheet=sheet).first().strategy
                job = services.create_job(self.admin, unit="blanks", product=product,
                                          sheet=sheet, strategy=strategy, quantity=100)
                job = services.calculate_job(self.admin, job, job.lock_version)
                self.assertIn(label, self.page("cutting:job_detail", job.pk))
                for name in ("plan_print", "summary_print", "summary_csv"):
                    text = self.page(f"cutting:{name}", job.pk, 1)
                    self.assertIn(line["code"], text, name)
                    self.assertIn(" ".join(line["designation"].split()), text, name)
        for name in ("cutting:job_list", "cutting:entry_list", "cutting:dashboard"):
            self.page(name)
