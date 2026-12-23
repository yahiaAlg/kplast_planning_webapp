from django.test import TestCase

from cutting import services
from cutting.forms import JobCreateForm, JobEditForm, PreviewForm, TrialForm
from cutting.planning import preview
from cutting.tests import test_services as base


class JobFormTests(TestCase):
    setUpTestData = base.WorkflowTests.__dict__["setUpTestData"]

    def data(self, **extra):
        return {"product": self.product.pk, "sheet": self.sheet.pk,
                "strategy": "STAGGERED_SCROLL", "quantity": 1000, **extra}

    def test_create_then_edit(self):
        form = JobCreateForm(self.data(unit="blanks"))
        self.assertTrue(form.is_valid(), form.errors)
        job = services.create_job(self.users["planner"], **form.inputs())
        self.assertEqual(job.current_revision.reject_allowance, 0)
        edit = JobEditForm(self.data(lock_version=job.lock_version, quantity=5),
                           revision=job.current_revision)
        self.assertTrue(edit.is_valid(), edit.errors)
        services.update_inputs(self.users["planner"], job, 0, **edit.changes())
        self.assertEqual(job.current_revision.quantity, 5)

    def test_preview_by_code(self):
        form = PreviewForm({"product_id": "DP-END-65", "sheet_id": "SH-E65",
                            "strategy": "STAGGERED_SCROLL", "quantity": "1000000",
                            "reject_allowance": "0.0075"})
        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(preview(**form.inputs())["result"]["sheets"], 6459)
        bad = PreviewForm({"product_id": "DP-END-65", "sheet_id": "SH-E65",
                           "strategy": "FLAN_GUILLOTINE"})
        self.assertFalse(bad.is_valid())
        self.assertEqual(bad.error_payload()["error"]["field"], "strategy")

    def test_trial_rejection_needs_reason(self):
        form = TrialForm({"lock_version": 0, "decision": "rejected"})
        self.assertEqual(set(form.errors), {"reason"})
