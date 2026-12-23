from django.test import TestCase
from django.urls import reverse

from core.tests.stubs import stub_templates
from cutting.models import CuttingJob
from cutting.tests import test_services


@stub_templates(*[f"cutting/{n}.html" for n in (
    "job_list", "job_form", "job_detail", "plan_list", "report_list")], "403.html")
class JobViewTests(TestCase):
    setUpTestData = classmethod(test_services.WorkflowTests.setUpTestData.__func__)

    def as_role(self, role):
        self.client.force_login(self.users[role])

    def post(self, action, job, **data):
        job.refresh_from_db()
        data.setdefault("lock_version", job.lock_version)
        return self.client.post(reverse(f"cutting:job_{action}", args=[job.pk]), data)

    def create(self):
        self.as_role("planner")
        response = self.client.post(reverse("cutting:job_create"), {
            "product": self.product.pk, "sheet": self.sheet.pk, "strategy": "STAGGERED_SCROLL",
            "quantity": 1000, "unit": "blanks"})
        self.assertEqual(response.status_code, 302)
        return CuttingJob.objects.get()

    def test_workflow(self):
        job = self.create()
        for role, action, data in (
                ("planner", "calculate", {}), ("planner", "submit", {}),
                ("methods", "approve", {}), ("methods", "release", {}),
                ("operator", "execute", {"sheets_cut": 7, "blanks_good": 1000})):
            self.as_role(role)
            with self.subTest(action):
                self.assertEqual(self.post(action, job, **data).status_code, 302)
        job.refresh_from_db()
        self.assertEqual((job.status, job.current_revision.psf_code), ("executed", "D11123112"))
        self.as_role("planner")
        response = self.post("revise", job, product=self.product.pk, sheet=self.sheet.pk,
                             strategy="STAGGERED_SCROLL", quantity=2000)
        self.assertEqual(response.status_code, 302)
        url = reverse("cutting:job_detail", args=[job.pk])
        self.assertIsNone(self.client.get(url).context["plan"])
        old = self.client.get(url, {"rev": 1}).context
        self.assertEqual((old["revision"].rev, old["forms"]), (1, {}))
        for name in ("job_list", "plan_list", "report_list", "job_create"):
            self.assertEqual(self.client.get(reverse(f"cutting:{name}")).status_code, 200, name)

    def test_refusals(self):
        job = self.create()
        response = self.post("calculate", job, lock_version=9)
        self.assertEqual(response.status_code, 409)
        self.assertEqual(self.post("cancel", job, reason="").status_code, 400)
        self.assertEqual(self.post("approve", job).status_code, 403)  # planner role
        self.as_role("methods")
        self.assertEqual(self.post("approve", job).status_code, 409)  # still a draft
        self.as_role("viewer")
        self.assertEqual(self.post("calculate", job).status_code, 403)
        self.assertEqual(self.client.get(reverse("cutting:job_create")).status_code, 403)
        url = reverse("cutting:job_detail", args=[job.pk])
        self.assertEqual(self.client.get(url).context["forms"], {})
        job.refresh_from_db()
        self.assertEqual(job.status, "draft")

    def test_edit_and_cancel(self):
        job = self.create()
        self.assertEqual(self.client.get(reverse("cutting:job_edit", args=[job.pk])).status_code,
                         200)
        self.assertEqual(self.client.get(reverse("cutting:job_revise", args=[job.pk])).status_code,
                         302)
        self.assertEqual(self.post("cancel", job, reason="Erreur").status_code, 302)
        job.refresh_from_db()
        self.assertEqual(job.status, "cancelled")
