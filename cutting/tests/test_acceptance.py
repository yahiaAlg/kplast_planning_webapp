"""Requirements §16 cases not covered elsewhere, run on the seed data."""
import xml.etree.ElementTree as ET
from datetime import date

from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.db import DatabaseError, connection, transaction
from django.test import TestCase
from django.urls import reverse

from core.errors import ServiceError
from core.models import AuditLog
from core.tests.stubs import stub_templates
from cutting import services
from cutting.models import PlanRevision
from engine.types import EngineError
from estimation.services import run_estimate
from refdata.models import CanFormat, LayoutTemplate, Sheet


@stub_templates("403.html", "refdata/form.html", "cutting/job_detail.html")
class AcceptanceTests(TestCase):
    fixtures = ["seed_v1_refdata", "seed_v1_estimation"]

    @classmethod
    def setUpTestData(cls):
        cls.users = {}
        for role in ("admin", "planner", "methods", "operator"):
            user = User.objects.create_user(role)
            user.profile.role = role
            user.profile.save()
            cls.users[role] = user

    def act(self, name, role, job, **kwargs):
        return getattr(services, name)(self.users[role], job, job.lock_version, **kwargs)

    def calculated(self, template):
        job = services.create_job(
            self.users["planner"], unit="blanks", product=template.product,
            sheet=template.sheet, strategy=template.strategy, quantity=1000)
        return self.act("calculate_job", "planner", job)

    def released(self, code="DP-END-65"):
        job = self.calculated(LayoutTemplate.objects.filter(product__code=code).order_by("pk")[0])
        job = self.act("submit", "planner", job)
        job = self.act("approve", "methods", job)
        return self.act("release", "methods", job)

    def test_tc30_every_layout_draws_each_blank(self):
        self.client.force_login(self.users["planner"])
        for template in LayoutTemplate.objects.select_related("product", "sheet"):
            with self.subTest(template.product.code):
                job = self.calculated(template)
                response = self.client.get(reverse("cutting:plan_svg", args=[job.pk, 1]))
                blanks = [e for e in ET.fromstring(response.content).iter()
                          if e.get("class") == "blank"]
                self.assertEqual(len(blanks), template.expected_count)

    def test_tc23_equal_sizes_stay_two_records(self):
        first = Sheet.objects.get(internal_id="SH-B52")
        Sheet.objects.create(
            internal_id="SH-B52-B", nature=first.nature, thickness=first.thickness,
            profile=first.profile, width=first.width, length=first.length)
        self.assertEqual(Sheet.objects.filter(width=926, length=1000).count(), 2)

    def test_tc24_planner_cannot_edit_a_sheet(self):
        sheet = Sheet.objects.get(internal_id="SH-B52")
        url = reverse("refdata:sheet_edit", args=[sheet.pk])
        self.client.force_login(self.users["planner"])
        self.assertEqual(self.client.get(url).status_code, 403)
        self.assertEqual(self.client.post(url, {"internal_id": "X"}).status_code, 403)

    def test_tc41_released_revision_cannot_change(self):
        job = self.released()
        pk = job.current_revision.pk
        with self.assertRaises(ValidationError):  # ORM
            PlanRevision.objects.filter(pk=pk).update(quantity=1)
        with self.assertRaises(DatabaseError), transaction.atomic():  # trigger, past the ORM
            with connection.cursor() as cursor:
                cursor.execute(f"UPDATE {PlanRevision._meta.db_table} SET quantity = 1 "
                               "WHERE id = %s", [pk])
        self.client.force_login(self.users["planner"])
        response = self.client.post(reverse("cutting:job_calculate", args=[job.pk]),
                                    {"lock_version": job.lock_version})
        self.assertEqual(response.status_code, 409)

    def test_tc45_execution_is_audited(self):
        job = self.act("record_execution", "operator", self.released(), sheets_cut=7,
                       blanks_good=1000)
        self.assertEqual(job.status, "executed")
        entry = AuditLog.objects.get(entity="cutting.ExecutionRecord", action="create")
        self.assertEqual((entry.after["sheets_cut"], entry.user), (7, self.users["operator"]))

    def test_tc53_eoe52_cannot_be_stamped(self):
        demand = [{"month": date(2027, 1, 1), "cans": 1000,
                   "can_format": CanFormat.objects.get(name="52 × 73"),
                   "sources": {"top": "stamped"}}]
        with self.assertRaises(ServiceError) as caught:
            run_estimate(self.users["planner"], name="x", demand=demand)
        self.assertEqual(caught.exception.code, "E-TEMPLATE")

    def test_engine_errors_are_french(self):
        error = ServiceError.from_engine(
            EngineError("E-INPUT", "Quantity must be greater than zero", "quantity"))
        self.assertEqual((error.status, "quantité" in str(error.message)), (400, True))
