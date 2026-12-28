from datetime import date
from decimal import Decimal as D

from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.test import TestCase
from django.utils import timezone

from core import records
from core.errors import ServiceError
from cutting import services
from cutting.api import released_plan
from cutting.models import CountUnblock, DismissedNotice, OrderEntry
from cutting.planning import compare_layouts, digest
from refdata.models import (CatalogueVersion, CutReference, CuttingProduct, DimensionCode,
                            FormerCode, LayoutTemplate, PsfEntry, Sheet, SourceDocument)


class WorkflowTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.users = {}
        for role in ("planner", "methods", "manager", "operator", "viewer"):
            user = User.objects.create_user(role)
            user.profile.role = role
            user.profile.save()
            cls.users[role] = user
        version = CatalogueVersion.objects.create(number=1)
        dimension = DimensionCode.objects.create(version=version, code="11", label="0.19×935×982")
        cut = CutReference.objects.create(version=version, ref_type="2", cut="31",
                                          label_fr="END 65 mm")
        version.published_at = timezone.make_aware(timezone.datetime(2026, 1, 1))
        version.save()
        drawing = SourceDocument.objects.create(number="211", title="END 65", status="active",
                                                date=date(2026, 1, 1))
        sheet_data = dict(nature="1", thickness=D("0.2"), profile="scroll", height=935,
                          mean_width=D("981.2"), scroll_depth=D("40.8"), status="active")
        cls.sheet = Sheet.objects.create(internal_id="SH-E65", dimension_code=dimension,
                                         **sheet_data)
        cls.uncoded = Sheet.objects.create(internal_id="SH-X", **sheet_data)
        cls.product = CuttingProduct.objects.create(
            code="DP-END-65", geometry="disc", role="bottom", cut_reference=cut,
            blank_diameter=D("80.6"), status="active")
        for sheet in (cls.sheet, cls.uncoded):
            LayoutTemplate.objects.create(
                product=cls.product, sheet=sheet, strategy="STAGGERED_SCROLL", web=1,
                margin_side=D("1.5"), margin_top=D("1.5"), min_edge_clearance=1,
                expected_count=156, drawing=drawing, validation="drawing", status="active")

    def calculated(self, sheet=None, strategy="STAGGERED_SCROLL"):
        job = services.create_job(
            self.users["planner"], unit="blanks", product=self.product,
            sheet=sheet or self.sheet, strategy=strategy, quantity=1_000_000,
            reject_allowance=D("0.0075"))
        return self.act("calculate_job", "planner", job)

    def act(self, name, role, job, *args, **kwargs):
        return getattr(services, name)(self.users[role], job, job.lock_version, *args, **kwargs)

    def refused(self, code, name, role, job, *args, **kwargs):
        with self.assertRaises(ServiceError) as caught:
            self.act(name, role, job, *args, **kwargs)
        self.assertEqual(caught.exception.code, code)

    def released(self):
        job = self.act("submit", "planner", self.calculated())
        job = self.act("approve", "methods", job)
        return self.act("release", "methods", job)

    def test_full_flow_and_frozen_snapshot(self):  # TC-40, 41, 45
        job = self.released()
        revision = job.current_revision
        self.assertEqual(revision.psf_code, "D11123112")
        self.sheet.thickness = D("0.19")
        self.sheet.save()
        revision.refresh_from_db()
        self.assertEqual(digest(revision.snapshot), revision.snapshot_sha256)
        self.assertEqual(released_plan(job.number, 1)["sheets"], 6459)
        revision.quantity = 1
        with self.assertRaises(ValidationError):
            revision.save()
        job = self.act("record_execution", "operator", job, sheets_cut=6459, blanks_good=1000000)
        self.assertEqual(job.status, "executed")

    def test_revision(self):  # TC-44
        job = self.act("revise", "planner", self.released(), quantity=500)
        self.assertEqual((job.status, job.current_revision.rev), ("draft", 2))
        self.assertEqual(released_plan(job.number, 1)["sheets"], 6459)
        self.refused("E-STATE", "cancel", "planner", job, "abandon")

    def test_guards(self):
        job = self.calculated()
        self.refused("E-ROLE", "submit", "viewer", job)
        stale = job.lock_version
        job = self.act("submit", "methods", job)
        with self.assertRaises(ServiceError) as caught:
            services.approve(self.users["methods"], job, stale)
        self.assertEqual(caught.exception.code, "E-VERSION")
        self.refused("E-SELF", "approve", "methods", job)

    def test_computed_needs_trial(self):  # TC-42
        job = self.calculated(strategy="STAGGERED_RECT")
        self.refused("E-TRIAL", "submit", "planner", job)
        job = self.act("decide_trial", "manager", job, approve=True)
        job = self.act("update_inputs", "planner", job, quantity=10)
        job = self.act("calculate_job", "planner", job)
        self.refused("E-TRIAL", "submit", "planner", job)  # old approval no longer counts
        job = self.act("decide_trial", "manager", job, approve=True)
        self.assertEqual(self.act("submit", "planner", job).status, "submitted")

    def test_order_records_freeze_with_the_release(self):
        job = self.calculated()
        revision = job.current_revision
        entry = PsfEntry.objects.create(
            article_code="D02110111", designation="END 65", sheet=self.sheet,
            product=self.product, status="active")
        link = OrderEntry.objects.create(revision=revision, entry=entry)
        methods = self.users["methods"]
        with self.assertRaises(IntegrityError), transaction.atomic():
            CountUnblock.objects.create(revision=revision, user=methods, reason="")
        unblock = CountUnblock.objects.create(revision=revision, user=methods, reason="essai")
        with self.assertRaises(ValidationError):
            unblock.save()  # written once
        job = self.act("release", "methods", self.act(
            "approve", "methods", self.act("submit", "planner", job)))
        former = FormerCode.objects.create(
            entry=entry, code="D15123112", catalogue_version=CatalogueVersion.objects.get(number=1))
        for on in (None, job.current_revision):  # kept on the entry, and on a released order
            DismissedNotice.objects.create(former_code=former, revision=on, user=methods)
            with self.assertRaises(IntegrityError), transaction.atomic():
                DismissedNotice.objects.create(former_code=former, revision=on, user=methods)
        for record in (link, unblock):
            with self.subTest(record), self.assertRaises(ValidationError):
                record.delete()
        with self.assertRaises(ValidationError):
            link.save()
        records.collect(job).groups()
        records.delete(job)  # the Administrator deletion still takes everything with it
        self.assertFalse(OrderEntry.objects.exists() or CountUnblock.objects.exists())

    def test_display_mode_default(self):
        for role, mode in (("planner", "technical"), ("manager", "simple"), ("viewer", "simple")):
            self.assertEqual(self.users[role].profile.effective_display_mode, mode)
        profile = self.users["viewer"].profile
        profile.display_mode = "technical"
        self.assertEqual(profile.effective_display_mode, "technical")

    def test_no_code_cannot_release(self):  # TC-22, TC-43
        job = self.act("submit", "planner", self.calculated(self.uncoded))
        job = self.act("approve", "methods", job)
        self.refused("E-NOCODE", "release", "methods", job)

    def test_compare(self):
        report = compare_layouts(self.product, self.sheet)
        self.assertEqual([e["pieces_per_sheet"] for e in report["entries"]], [156, 150, 132])
