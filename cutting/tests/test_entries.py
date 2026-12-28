"""Saving a new entry and ordering it (FS §5.6-§5.8; TC-65, TC-66)."""
from dataclasses import replace
from decimal import Decimal as D

from django.contrib.auth.models import User
from django.test import TestCase
from django.utils import timezone

from core.errors import ServiceError
from cutting import entries, services
from cutting.models import CuttingJob, OrderEntry
from refdata.models import (CatalogueVersion, CutReference, CuttingProduct, DimensionCode, FormerCode,
                            PsfEntry, RawMaterial, Sheet)


class EntryCase(TestCase):
    fixtures = ["seed_v1_refdata"]

    @classmethod
    def setUpTestData(cls):
        cls.users = {}
        for role in ("admin", "planner", "methods", "manager", "viewer"):
            user = User.objects.create_user(role)
            user.profile.role = role
            user.profile.save()
            cls.users[role] = user

    def body(self, **changes):
        """TC-65: the Ø73 sheet with a can height of 90."""
        material = Sheet.objects.get(internal_id="SH-B101").raw_material
        base = entries.Dimensioning(
            material=material, part="body", diameter=D(73), can_height=D(90),
            sheet_length=D(926), flan_height=D("94.1"), flan_length=D("229.97"))
        return replace(base, **changes)

    def save(self, d, **kwargs):
        return entries.save_entry(self.users["planner"], d, **{"confirmed": True, **kwargs})

    def order(self, entry):
        return entries.place_order(self.users["planner"], entry, quantity=1000, unit="blanks")

    def act(self, name, role, job, **kwargs):
        return getattr(services, name)(self.users[role], job, job.lock_version, **kwargs)


class EntryTests(EntryCase):
    def test_existing_codes(self):
        entry = self.save(self.body())
        self.assertEqual(entry.article_code, "D04110311")
        self.assertEqual(entry.status, "draft")
        self.assertFalse(entry.proposed_dimension or entry.proposed_cut)
        self.assertEqual(entry.sheet.internal_id, "SH-B101")
        job = self.order(entry)
        revision = job.current_revision
        self.assertEqual(job.status, "calculated")
        self.assertEqual(revision.snapshot["plan"]["result"]["pieces_per_sheet"], 40)
        self.assertEqual(revision.psf_code, "D04110311")
        self.assertEqual(revision.entry_link.entry, entry)
        entry.refresh_from_db()
        self.assertIsNotNone(entry.last_used_at)
        self.assertEqual(entry.version, 1)
        self.assertNotIn("N-", str(entry.product))

    def test_new_sheet_size_is_proposed_and_not_releasable(self):
        entry = self.save(self.body(sheet_length=D(1100)))
        self.assertTrue(entry.proposed_dimension)
        self.assertEqual(entry.article_code, "D15110311")
        self.assertEqual(entry.sheet.status, "draft")
        self.assertEqual(entry.sheet.dimension_code.version.number, 0)
        job = self.order(entry)
        self.assertEqual(job.current_revision.psf_code, "")
        job = self.act("decide_trial", "manager", job, approve=True)
        job = self.act("submit", "planner", job)
        job = self.act("approve", "methods", job)
        with self.assertRaises(ServiceError):
            self.act("release", "methods", job)

    def test_second_new_size_takes_another_place(self):
        self.save(self.body(sheet_length=D(1100)))
        second = self.save(self.body(sheet_length=D(1200)))
        self.assertEqual(second.sheet.dimension_code.code, "20")

    def test_draft_entry_is_not_releasable_even_with_a_code(self):
        job = self.order(self.save(self.body()))
        job = self.act("decide_trial", "manager", job, approve=True)
        job = self.act("submit", "planner", job)
        job = self.act("approve", "methods", job)
        with self.assertRaises(ServiceError) as caught:
            self.act("release", "methods", job)
        self.assertEqual(caught.exception.code, "E-DRAFT")

    def test_match_is_refused_and_names_the_entry(self):
        first = self.save(self.body())
        with self.assertRaises(ServiceError) as caught:
            self.save(self.body(flan_height=D("94.12")))
        self.assertEqual((caught.exception.code, caught.exception.entry), ("E-MATCH", first.pk))

    def test_nothing_saved_when_refused(self):
        def counts():
            return [m.objects.count() for m in
                    (PsfEntry, Sheet, CuttingProduct, CuttingJob, CatalogueVersion)]
        before = counts()
        refused = (
            (self.body(), {"confirmed": False}, "E-CONFIRM"),
            (self.body(flan_length=D(2000)), {}, None),  # does not fit the sheet
            (self.body(overlap=D(3)), {}, "E-INPUT"),
        )
        for d, kwargs, code in refused:
            with self.assertRaises(ServiceError) as caught:
                self.save(d, **kwargs)
            if code:
                self.assertEqual(caught.exception.code, code)
            self.assertEqual(counts(), before)
        with self.assertRaises(ServiceError):
            entries.save_entry(self.users["viewer"], self.body(), confirmed=True)

    def test_new_diameter_reserves_a_cut(self):
        material = RawMaterial.objects.create(
            supply_form="coil", nature="2", thickness=D("0.19"), width=D(900))
        entry = self.save(entries.Dimensioning(
            material=material, part="end", diameter=D(84), sheet_length=D("955.4"),
            blank_diameter=D(100)))
        self.assertTrue(entry.proposed_cut)
        self.assertEqual(entry.product.cut_reference.version.number, 0)
        self.assertEqual(entry.sheet.profile, "scroll")

    def test_revision_keeps_the_entry(self):
        job = self.order(self.save(self.body()))
        job = self.act("decide_trial", "manager", job, approve=True)
        job = self.act("submit", "planner", job)
        job = self.act("approve", "methods", job)
        job = self.act("revise", "planner", job, quantity=2000)
        self.assertEqual(OrderEntry.objects.filter(revision__job=job).count(), 2)


class ValidationTests(EntryCase):
    """TC-72, TC-77 to TC-79."""

    def validate(self, entry, **kwargs):
        return entries.validate_entry(self.users["methods"], entry, **kwargs)

    def preview(self, entry):
        return entries.preview_validation(self.users["methods"], entry)

    def publish_places(self, **lengths):
        """A version 2 holding, from code 15 up, sizes 0.16 x 952 x length."""
        old = CatalogueVersion.objects.get(number=1)
        new = CatalogueVersion.objects.create(number=2)
        for row in old.dimensioncodes.all():
            DimensionCode.objects.create(
                version=new, code=row.code, label=row.label, thickness=row.thickness,
                first=row.first, second=row.second)
        for row in old.cutreferences.all():
            CutReference.objects.create(
                version=new, ref_type=row.ref_type, cut=row.cut, label_fr=row.label_fr)
        for code, length in lengths.items():
            DimensionCode.objects.create(
                version=new, code=code[1:], label=str(length), thickness=D("0.16"),
                first=D(952), second=D(length))
        new.published_at = timezone.now()
        new.save()

    def codes(self):
        version = CatalogueVersion.objects.order_by("-number").first()
        return {r.code: int(r.second) for r in version.dimensioncodes.filter(code__gte="13")}

    def test_new_code_is_published_with_all_former_ones(self):
        entry = self.save(self.body(sheet_length=D(1100)))
        before = set(DimensionCode.objects.filter(version__number=1)
                     .values_list("code", flat=True))
        entry = self.validate(entry)
        version = CatalogueVersion.objects.order_by("-number").first()
        self.assertIsNotNone(version.published_at)
        self.assertEqual(set(version.dimensioncodes.values_list("code", flat=True)),
                         before | {"15"})
        self.assertEqual((entry.status, entry.article_code), ("active", "D15110311"))
        self.assertEqual(entry.validated_by, self.users["methods"])
        self.assertEqual({entry.sheet.status, entry.product.status, entry.template.status},
                         {"active"})
        self.assertEqual(entry.sheet.dimension_code.version, version)
        self.assertFalse(DimensionCode.objects.filter(version__number=0).exists())
        self.assertFalse(Sheet.objects.filter(dimension_code__version__number=1).exists())
        job = self.order(entry)
        self.assertEqual(job.current_revision.psf_code, "D15110311")
        job = self.act("decide_trial", "manager", job, approve=True)
        job = self.act("submit", "planner", job)
        job = self.act("approve", "methods", job)
        self.assertEqual(self.act("release", "methods", job).status, "released")

    def test_known_codes_need_no_new_version(self):
        entry = self.validate(self.save(self.body()))
        self.assertEqual((entry.status, entry.article_code), ("active", "D04110311"))
        self.assertEqual(CatalogueVersion.objects.filter(number__gt=1).count(), 0)

    def test_middle_vacant_place_moves_nothing(self):
        self.publish_places(c15=1100, c20=1300)
        entry = self.save(self.body(sheet_length=D(1200)))
        self.assertEqual(self.preview(entry).moves, ())
        self.validate(entry)
        self.assertEqual(self.codes(), {"15": 1100, "17": 1200, "20": 1300})

    def test_confirmed_shift_keeps_former_codes_and_released_plans(self):
        self.publish_places(c15=1100, c17=1300)
        second = self.validate(self.save(self.body(sheet_length=D(1200))))  # takes 16
        job = self.order(second)
        job = self.act("decide_trial", "manager", job, approve=True)
        job = self.act("submit", "planner", job)
        job = self.act("approve", "methods", job)
        job = self.act("release", "methods", job)

        entry = self.save(self.body(sheet_length=D(1150)))
        shown = self.preview(entry)
        self.assertEqual(shown.moves, (("16", "17"), ("17", "18")))
        self.assertEqual([(e.pk, old, new) for e, old, new in shown.entries],
                         [(second.pk, "D16110311", "D17110311")])
        self.assertEqual(list(shown.revisions), [job.current_revision])
        with self.assertRaises(ServiceError) as caught:
            self.validate(entry)
        self.assertEqual(caught.exception.code, "E-SHIFT")

        previous = CatalogueVersion.objects.order_by("-number").first()
        entry = self.validate(entry, moves=shown.moves)
        self.assertEqual(entry.article_code, "D16110311")
        self.assertEqual(self.codes(), {"15": 1100, "16": 1150, "17": 1200, "18": 1300})
        second.refresh_from_db()
        self.assertEqual(second.article_code, "D17110311")
        self.assertEqual(second.sheet.dimension_code.code, "17")
        former = FormerCode.objects.get(code="D16110311")
        self.assertEqual((former.entry, former.catalogue_version), (second, previous))
        self.assertEqual(job.current_revision.psf_code, "D16110311")

    def test_drafts_of_one_size_get_the_published_code_together(self):
        first = self.save(self.body(sheet_length=D(1100)))
        second = self.save(self.body(sheet_length=D(1100), can_height=D(95),
                                     flan_height=D("99.1")))
        self.validate(first)
        second.refresh_from_db()
        self.assertFalse(second.proposed_dimension)
        self.assertEqual(second.article_code, "D15110311")
        self.assertEqual(second.status, "draft")

    def test_two_drafts_needing_one_place_keep_their_own_rows(self):
        self.publish_places(c15=1100, c16=1300)
        first = self.save(self.body(sheet_length=D(1200)))
        second = self.save(self.body(sheet_length=D(1150)))
        self.assertNotEqual(first.sheet.dimension_code, second.sheet.dimension_code)
        for entry in (first, second):
            self.validate(entry, moves=self.preview(entry).moves)
        self.assertEqual([v for _k, v in sorted(self.codes().items())], [1100, 1150, 1200, 1300])

    def test_new_cut_is_published(self):
        material = RawMaterial.objects.create(
            supply_form="coil", nature="2", thickness=D("0.19"), width=D(900))
        entry = self.save(entries.Dimensioning(
            material=material, part="end", diameter=D(84), sheet_length=D("955.4"),
            blank_diameter=D(100)))
        entry = self.validate(entry)
        self.assertFalse(entry.proposed_cut)
        self.assertIsNotNone(entry.product.cut_reference.version.published_at)
        self.assertEqual(entry.article_code[5:7], entry.product.cut_reference.cut)
        self.assertFalse(CutReference.objects.filter(version__number=0).exists())

    def test_only_methods_and_admin_validate_a_draft_once(self):
        entry = self.save(self.body())
        for role in ("planner", "manager", "viewer"):
            with self.assertRaises(ServiceError):
                entries.validate_entry(self.users[role], entry)
        self.validate(entry)
        with self.assertRaises(ServiceError) as caught:
            self.validate(entry)
        self.assertEqual(caught.exception.code, "E-STATE")
