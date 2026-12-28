"""Administrator deletion and approval (core.records)."""
from datetime import date
from decimal import Decimal

from django.apps import apps
from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.db import DatabaseError, connection, transaction
from django.test import TestCase
from django.urls import reverse

from core import records
from core.models import AuditLog, PurgeLock
from cutting import services
from cutting.models import CuttingJob, PlanRevision
from estimation.services import run_estimate
from refdata.models import CanFormat, CuttingProduct, DimensionCode, Sheet, SourceDocument
from refdata.services import register_material


class RecordTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_data", verbosity=0)
        cls.admin = User.objects.create_superuser("admin", password="x")
        cls.sheet = Sheet.objects.get(internal_id="SH-B52")
        cls.product = CuttingProduct.objects.get(code="FP-52-73")
        run_estimate(cls.admin, name="B", demand=[
            {"month": date(2027, 1, 1), "can_format": CanFormat.objects.first(), "cans": 1000}])

    def setUp(self):
        self.client.force_login(self.admin)

    def job(self, release=True):
        job = services.create_job(self.admin, unit="blanks", product=self.product,
                                  sheet=self.sheet, strategy="FLAN_GUILLOTINE", quantity=100)
        job = services.calculate_job(self.admin, job, job.lock_version)
        job = services.approve(self.admin, job, job.lock_version)  # direct approval
        return services.release(self.admin, job, job.lock_version) if release else job

    def url(self, obj, action="delete"):
        return reverse(f"core:record_{action}", args=[records.label(obj), obj.pk])

    def test_released_plan_needs_the_warning_to_be_confirmed(self):
        job = self.job()
        revision = job.current_revision
        with self.assertRaises(ValidationError):
            revision.delete()
        with self.assertRaises(DatabaseError), transaction.atomic(), connection.cursor() as c:
            c.execute("DELETE FROM cutting_planrevision WHERE id = %s", [revision.pk])
        self.assertContains(self.client.get(self.url(revision)), "confirm_released")
        self.client.post(self.url(revision))
        self.assertTrue(PlanRevision.objects.filter(pk=revision.pk).exists())
        journal = AuditLog.objects.count()
        response = self.client.post(self.url(revision), {"confirm_released": "on"})
        self.assertRedirects(response, reverse("cutting:job_list"))  # its only revision
        self.assertFalse(CuttingJob.objects.filter(pk=job.pk).exists())
        self.assertFalse(PurgeLock.objects.exists())
        self.assertGreater(AuditLog.objects.count(), journal)

    def test_deleting_the_latest_revision_restores_the_earlier_state(self):
        job = self.job()
        job = services.revise(self.admin, job, job.lock_version)
        records.delete(job.current_revision)
        job.refresh_from_db()
        self.assertEqual((job.status, job.revisions.count()), ("released", 1))

    def test_what_can_stand_alone_is_detached(self):
        drawing = SourceDocument.objects.filter(templates__isnull=False).first()
        template = drawing.templates.first()
        records.delete(drawing)
        template.refresh_from_db()
        self.assertEqual((template.drawing, template.validation), (None, "computed"))

    def test_every_kind_of_record_can_be_deleted(self):
        self.job()
        for name in records.RECORDS:
            model = apps.get_model(name)
            for obj in (model.objects.first(), model.objects.last()):
                if obj is None:
                    continue
                with self.subTest(name, pk=obj.pk), transaction.atomic():
                    self.assertEqual(self.client.get(self.url(obj)).status_code, 200)
                    pk = obj.pk
                    records.delete(model.objects.get(pk=pk))
                    self.assertFalse(model.objects.filter(pk=pk).exists())
                    connection.check_constraints()
                    transaction.set_rollback(True)

    def test_approve_activates_a_reference(self):
        sheet = Sheet.objects.create(internal_id="D", nature="1", thickness=1, profile="rect",
                                     width=1, length=1)
        self.client.post(self.url(sheet, "approve"))
        sheet.refresh_from_db()
        self.assertEqual(sheet.status, "active")

    def test_approving_a_bundle_article_also_activates_its_sheet(self):
        material = register_material(
            self.admin, supply_form="bundle", nature="1", thickness=Decimal("0.21"),
            width=Decimal(700), sheet_length=Decimal(800), profile="rect")
        self.assertEqual(material.sheets.get().status, "draft")
        self.client.post(self.url(material, "approve"))
        material.refresh_from_db()
        self.assertEqual((material.status, material.sheets.get().status), ("active", "active"))

    def test_admin_edits_a_published_code_and_sees_the_buttons(self):
        code = DimensionCode.objects.first()
        url = reverse("refdata:dimension_edit", args=[code.pk])
        self.assertContains(self.client.get(url), self.url(code))
        for name in ("refdata:sheet_list", "estimation:rate_list", "estimation:estimate_list"):
            self.assertContains(self.client.get(reverse(name)), "bx-trash")
        self.assertContains(self.client.get(reverse("refdata:sheet_list")),
                            reverse("refdata:sheet_edit", args=[self.sheet.pk]))
        job = self.job(release=False)
        self.assertContains(self.client.get(reverse("cutting:job_detail", args=[job.pk])),
                            self.url(job))

    def test_other_roles_are_refused(self):
        user = User.objects.create_user("m")
        user.profile.role = "methods"
        user.profile.save()
        self.client.force_login(user)
        self.assertEqual(self.client.post(self.url(self.sheet)).status_code, 403)
        self.assertEqual(self.client.post(self.url(self.sheet, "approve")).status_code, 403)
        self.assertNotContains(self.client.get(reverse("refdata:sheet_list")), "bx-trash")
