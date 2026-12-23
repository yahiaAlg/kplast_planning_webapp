from django.test import TestCase

from cutting import services
from cutting.dashboard import dashboard_data
from cutting.tests import test_services as base


class DashboardTests(TestCase):
    setUpTestData = base.WorkflowTests.__dict__["setUpTestData"]

    def test_counts_and_planned_totals(self):
        planner, methods = self.users["planner"], self.users["methods"]
        job = services.create_job(planner, unit="blanks", product=self.product,
                                  sheet=self.sheet, strategy="STAGGERED_SCROLL",
                                  quantity=1_000_000)
        job = services.calculate_job(planner, job, 0)
        self.assertEqual(dashboard_data()["planned_sheets"], 0)
        job = services.submit(planner, job, job.lock_version)
        services.approve(methods, job, job.lock_version)
        data = dashboard_data()
        counts = {row["status"]: row["count"] for row in data["jobs_by_status"]}
        self.assertEqual(counts["approved"], 1)
        self.assertEqual((data["planned_sheets"], data["average_utilization"]),
                         (6411, "86.76"))
        self.assertEqual(data["charts"]["mass_by_sheet"]["labels"], ["SH-E65"])
