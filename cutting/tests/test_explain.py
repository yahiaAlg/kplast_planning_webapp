"""The job page's formula cards must agree with the frozen plan they explain."""
from decimal import Decimal

from django.contrib.auth.models import User
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse

from cutting import services
from cutting.explain import explain, num
from cutting.reports import coil_figures, summary_rows
from cutting.tests.test_entries import EntryCase
from refdata.models import CuttingProduct, RawMaterial, Sheet


class ExplainTests(TestCase):
    @classmethod
    def setUpTestData(cls) -> None:
        call_command("seed_data", verbosity=0)
        cls.user = User.objects.create_superuser("admin", "a@b.local", "x-Pass-2026!")

    def job(self, product: str, sheet: str, strategy: str) -> "services.CuttingJob":
        job = services.create_job(
            self.user, unit="blanks", reject_allowance=Decimal("0.01"), strategy=strategy,
            product=CuttingProduct.objects.get(code=product),
            sheet=Sheet.objects.get(internal_id=sheet), quantity=1_000_000)
        return services.calculate_job(self.user, job, job.lock_version)

    def test_flan_cards(self) -> None:
        job = self.job("FP-52-73", "SH-B52", "FLAN_GUILLOTINE")
        data = explain(job.current_revision.snapshot)
        cards = data["cards"]
        self.assertEqual({f["key"] for f in data["facts"]} - set(cards), set())
        across, down = cards["pieces"]["steps"][0], cards["pieces"]["steps"][1]
        self.assertTrue(across[3].startswith("12 "))
        self.assertTrue(down[3].startswith("6 "))
        self.assertIn("14\u202f028", cards["sheets"]["summary"])
        self.assertIn("15\u202f295,64", cards["mass"]["summary"])
        self.assertIn("27\u202f612", cards["welding"]["summary"])
        # The four bands are the whole waste (rounding of the stored area aside).
        total = sum((m["box"][2] * m["box"][3] for m in data["plan"]["margins"]), 0.0)
        trim = float(job.current_revision.snapshot["plan"]["area_mm2"]["trim"])
        self.assertAlmostEqual(total, trim, delta=1)

    def test_disc_cards(self) -> None:
        job = self.job("DP-END-52", "SH-E52", "STAGGERED_SCROLL")
        data = explain(job.current_revision.snapshot)
        self.assertEqual({f["key"] for f in data["facts"]} - set(data["cards"]), set())
        self.assertIn("14 × 13 = 182", data["cards"]["pieces"]["summary"])
        self.assertNotIn("welding", data["cards"])
        self.assertEqual(data["plan"]["margins"], [])

    def test_page_carries_the_cards(self) -> None:
        job = self.job("FP-52-73", "SH-B52", "FLAN_GUILLOTINE")
        self.client.force_login(self.user)
        response = self.client.get(reverse("cutting:job_detail", args=[job.pk]))
        for text in ('id="cards"', 'id="canvas"', 'data-card="welding"', 'data-legend="T1_rest"'):
            self.assertContains(response, text)

    def test_figures_are_french(self) -> None:
        self.assertEqual(num("1234567.5000"), "1\u202f234\u202f567,5")
        self.assertEqual(num(12), "12")

class CoilMarginTests(EntryCase):  # TC-85
    def order_with_margins(self):
        coil = RawMaterial.objects.create(supply_form="coil", nature="1", grade="TH550",
                                          thickness=Decimal("0.16"), width=Decimal(962),
                                          status="active")
        return self.order(self.save(self.body(
            material=coil, margin_mode="both", margin_left=Decimal(5),
            margin_right=Decimal(5))))

    def test_order_and_summary_give_coil_steel_and_margin_scrap(self):
        revision = self.order_with_margins().current_revision
        figures = coil_figures(revision.snapshot)
        self.assertEqual([num(figures["sheet"][k]) for k in ("coil_kg", "sheet_kg", "scrap_kg")],
                         ["1,119", "1,107", "0,012"])
        sheets = revision.snapshot["plan"]["result"]["sheets"]
        self.assertEqual(figures["order"]["coil_kg"], figures["sheet"]["coil_kg"] * sheets)
        rows = dict(summary_rows(revision))
        self.assertEqual(rows["Chute de marges (kg)"], figures["order"]["scrap_kg"])
        data = explain(revision.snapshot)
        self.assertEqual({f["key"] for f in data["facts"]} - set(data["cards"]), set())
        self.assertIn("margin_scrap", data["cards"])
        # Without the article (frozen before it was kept), the margins give the same width.
        del revision.snapshot["references"]["raw_material"]
        self.assertEqual(coil_figures(revision.snapshot), figures)

    def test_nothing_without_margins(self):
        revision = self.order(self.save(self.body())).current_revision
        self.assertIsNone(coil_figures(revision.snapshot))
        self.assertNotIn("Chute de marges (kg)", dict(summary_rows(revision)))
        self.assertNotIn("coil", explain(revision.snapshot)["cards"])

