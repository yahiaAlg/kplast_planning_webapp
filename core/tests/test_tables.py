"""Sort and per-column filter (core.tables) and every paginated list with them."""
import re
from datetime import date
from decimal import Decimal

from django.contrib.auth.models import User
from django.core.management import call_command
from django.test import SimpleTestCase, TestCase
from django.urls import reverse

from core.tables import Shown, arrange, fold
from cutting import services
from estimation.models import Estimate
from refdata.models import LayoutTemplate

COLUMNS = {"n": lambda r: r[0], "t": lambda r: r[1]}
ROWS = [(Decimal("0.2"), "Thon 10"), (None, "Été"), (Decimal("0.16"), "Thon 9")]


class ArrangeTests(SimpleTestCase):
    def test_sort_by_value_with_empty_last(self) -> None:
        self.assertEqual([r[0] for r in arrange(ROWS, COLUMNS, {"sort": "n"})],
                         [Decimal("0.16"), Decimal("0.2"), None])
        self.assertEqual([r[0] for r in arrange(ROWS, COLUMNS, {"sort": "-n"})],
                         [Decimal("0.2"), Decimal("0.16"), None])
        self.assertEqual([r[1] for r in arrange(ROWS, COLUMNS, {"sort": "t"})],
                         ["Été", "Thon 9", "Thon 10"])

    def test_filter_ignores_case_accents_and_decimal_comma(self) -> None:
        self.assertEqual(list(arrange(ROWS, COLUMNS, {"f_t": "ete"})), [ROWS[1]])
        self.assertEqual(list(arrange(ROWS, COLUMNS, {"f_n": "0,1", "f_t": "THON"})), [ROWS[2]])
        self.assertEqual(fold("1\xa0234,50"), "1234.50")
        self.assertEqual(list(arrange([Shown(date(2027, 1, 1), "01/2027")],
                                      {"p": lambda r: r}, {"f_p": "2027"}))[0].text, "01/2027")

    def test_untouched_without_parameters(self) -> None:
        self.assertIs(arrange(ROWS, COLUMNS, {"sort": "unknown", "f_n": " "}), ROWS)


class ListPageTests(TestCase):
    @classmethod
    def setUpTestData(cls) -> None:
        call_command("seed_data", verbosity=0)
        cls.admin = User.objects.create_superuser("root", password="x")
        # seeded data has no order or estimate: without one their columns are never read
        template = LayoutTemplate.objects.filter(status="active").first()
        assert template is not None
        job = services.create_job(cls.admin, unit="blanks", product=template.product,
                                  sheet=template.sheet, strategy=template.strategy, quantity=100)
        services.calculate_job(cls.admin, job, job.lock_version)
        Estimate.objects.create(name="Budget", period_start=date(2027, 1, 1),
                                period_end=date(2027, 3, 1), created_by=cls.admin)

    def test_every_list_sorts_and_filters_on_each_column(self) -> None:
        self.client.force_login(self.admin)
        names = ["cutting:entry_list", "cutting:job_list", "cutting:plan_list", "cutting:report_list",
                 "estimation:estimate_list", "estimation:machine_list", "estimation:price_list",
                 "estimation:rate_list", "refdata:drawing_list", "refdata:format_list",
                 "refdata:material_list", "refdata:product_list", "refdata:register_list",
                 "refdata:sheet_list", "refdata:template_list", "refdata:version_list",
                 "core:audit_log"]
        for name in names:
            url = reverse(name)
            page = self.client.get(url)
            self.assertEqual(page.status_code, 200, name)
            keys = re.findall(r'data-col="(\w+)"', page.content.decode())
            self.assertTrue(keys, name)
            for key in keys:
                for params in ({"sort": key}, {"sort": f"-{key}"}, {f"f_{key}": "a"}):
                    self.assertEqual(self.client.get(url, params).status_code, 200, (name, params))
            self.assertContains(self.client.get(url, {f"f_{keys[0]}": "zzzz"}), "Aucun")

    def test_filter_reaches_every_page(self) -> None:
        self.client.force_login(self.admin)
        url = reverse("refdata:sheet_list")
        first = self.client.get(url).context["page_obj"].paginator
        last = list(first.object_list)[-1]
        found = self.client.get(url, {"f_id": str(last)}).context["page_obj"]
        self.assertIn(last, list(found))
