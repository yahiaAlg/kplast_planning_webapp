"""Release checks on the raw material and the declared count (FS §6.3, §6.5, §10.3; TC-75)."""
from decimal import Decimal as D

from core.errors import ServiceError
from core.models import AuditLog
from cutting import entries, services
from cutting.models import CountUnblock
from cutting.reports import warning_texts
from cutting.tests.test_entries import EntryCase
from refdata.models import PsfEntry, RawMaterial
from refdata.services import register_material, validate_material


class ReleaseTests(EntryCase):
    def approved(self, entry):
        job = self.order(entry)
        if job.current_revision.snapshot["plan"]["data_status"] == "computed":
            job = self.act("decide_trial", "manager", job, approve=True)
        job = self.act("submit", "planner", job)
        return self.act("approve", "methods", job)

    def validate(self, entry):
        return entries.validate_entry(self.users["methods"], entry)

    def refused(self, job, code):
        with self.assertRaises(ServiceError) as caught:
            self.act("release", "methods", job)
        self.assertEqual(caught.exception.code, code)

    def warnings(self, job):
        return warning_texts(job.current_revision.snapshot)

    def bundle_entry(self, declared):
        """The 73/70 h101 part on a 952 x 930 bundle: a size with no entry yet."""
        listed = PsfEntry.objects.get(sheet__internal_id="SH-B101", product__can_height=101)
        material = register_material(
            self.users["planner"], supply_form="bundle", nature="1", thickness=D("0.16"),
            width=D(952), sheet_length=D(930), profile="rect", declared_count=declared,
            declared_product=listed.product)
        entry = self.save(self.body(
            material=material, sheet_length=None, can_height=listed.product.can_height,
            flan_height=listed.product.welding_height,
            flan_length=listed.product.blank_length))
        return material, entry

    def test_draft_material_warns_then_blocks(self):
        material = RawMaterial.objects.create(
            supply_form="coil", nature="1", thickness=D("0.16"), width=D(952))
        entry = self.save(self.body(material=material))
        entry = self.validate(entry)
        job = self.approved(entry)
        self.assertIn("W-DRAFT-MATERIAL", self.warnings(job))
        self.refused(job, "E-DRAFT")
        validate_material(self.users["methods"], material)
        self.assertEqual(self.act("release", "methods", job).status, "released")

    def test_declared_count_mismatch_blocks_until_corrected(self):
        material, entry = self.bundle_entry(32)
        entry = self.validate(entry)
        validate_material(self.users["methods"], material)
        job = self.approved(entry)
        self.assertEqual(job.current_revision.snapshot["plan"]["result"]["pieces_per_sheet"], 36)
        self.assertIn("W-COUNT 32 36", self.warnings(job))
        self.refused(job, "E-DECLARED")
        RawMaterial.objects.filter(pk=material.pk).update(declared_count=36)
        self.assertEqual(self.act("release", "methods", job).status, "released")

    def blocked(self):
        material, entry = self.bundle_entry(32)
        entry = self.validate(entry)
        validate_material(self.users["methods"], material)
        return material, self.approved(entry)

    def unblock(self, role, job, reason="Compté à l'atelier"):
        return self.act("release_unblocked", role, job, reason=reason)

    def test_only_the_admin_unblocks_with_a_reason(self):  # TC-81
        _material, job = self.blocked()
        self.assertEqual(services.count_difference(job.current_revision), {
            "declared": 32, "computed": 36, "sheets": 28, "sheets_declared": 32})
        for role, reason, code in (("methods", "x", "E-ROLE"), ("planner", "x", "E-ROLE"),
                                   ("admin", "  ", "E-INPUT")):
            with self.assertRaises(ServiceError) as caught:
                self.unblock(role, job, reason)
            self.assertEqual(caught.exception.code, code)
        self.assertFalse(CountUnblock.objects.exists())

        job = self.unblock("admin", job)
        self.assertEqual(job.status, "released")
        unblock = job.current_revision.count_unblock
        self.assertEqual((unblock.user, unblock.reason),
                         (self.users["admin"], "Compté à l'atelier"))
        self.assertEqual(job.current_revision.snapshot["plan"]["result"]["sheets"], 28)
        log = AuditLog.objects.get(action="unblock")
        self.assertEqual((log.user, log.after["declared"], log.after["reason"]),
                         (self.users["admin"], 32, "Compté à l'atelier"))

        # the unblock covers that revision only
        job = self.act("revise", "planner", job, quantity=2000)
        job = self.act("calculate_job", "planner", job)
        job = self.act("decide_trial", "manager", job, approve=True)
        job = self.act("submit", "planner", job)
        job = self.act("approve", "methods", job)
        self.refused(job, "E-DECLARED")

    def test_unblock_lifts_the_count_check_only(self):
        material, job = self.blocked()
        RawMaterial.objects.filter(pk=material.pk).update(status="draft")
        with self.assertRaises(ServiceError) as caught:
            self.unblock("admin", job)
        self.assertEqual(caught.exception.code, "E-DRAFT")
        self.assertFalse(CountUnblock.objects.exists())
        self.assertFalse(AuditLog.objects.filter(action="unblock").exists())

    def test_nothing_to_unblock(self):
        job = self.approved(self.validate(self.save(self.body())))
        with self.assertRaises(ServiceError) as caught:
            self.unblock("admin", job)
        self.assertEqual(caught.exception.code, "E-STATE")

    def test_draft_bundle_is_calculated_with_warnings(self):
        _material, entry = self.bundle_entry(32)
        job = self.order(entry)
        self.assertEqual(job.status, "calculated")
        for code in ("W-DRAFT-MATERIAL", "W-DRAFT-REF", "W-COUNT 32 36"):
            self.assertIn(code, self.warnings(job))

    def test_bundle_sizes_hold_different_places(self):
        _material, first = self.bundle_entry(32)
        other = register_material(
            self.users["planner"], supply_form="bundle", nature="1", thickness=D("0.16"),
            width=D(952), sheet_length=D(940), profile="rect")
        second = self.save(self.body(material=other, sheet_length=None))
        self.assertNotEqual(first.article_code[1:3], second.article_code[1:3])

    def test_archived_entry_or_material_blocks(self):
        entry = self.validate(self.save(self.body()))
        job = self.approved(entry)
        material = entry.sheet.raw_material
        for model, pk in ((PsfEntry, entry.pk), (RawMaterial, material.pk)):
            model.objects.filter(pk=pk).update(status="archived")
            self.refused(job, "E-REF")
            model.objects.filter(pk=pk).update(status="active")
        self.assertEqual(self.act("release", "methods", job).status, "released")
