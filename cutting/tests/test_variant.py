"""Ordering an entry on another article and bundle layout variants (FS §5.6, §6.5;
TC-75, TC-82)."""
from decimal import Decimal as D

from core.errors import ServiceError
from cutting import entries
from cutting.models import OrderEntry
from cutting.reports import warning_texts
from cutting.tests.test_entries import EntryCase
from refdata.models import LayoutTemplate, LayoutVariant, PsfEntry, Sheet
from refdata.services import register_material, validate_material

TRIM = {"t1": D("3.5")}


class OtherArticleCase(EntryCase):
    def setUp(self):
        self.listed = PsfEntry.objects.get(sheet__internal_id="SH-B101", product__can_height=101)

    def material(self, supply_form="bundle", width=952, **fields):
        if supply_form == "bundle":
            fields = {"sheet_length": D(926), "profile": "rect", "declared_count": 32,
                      "declared_product": self.listed.product, **fields}
        return register_material(
            self.users["planner"], supply_form=supply_form, nature="1", thickness=D("0.16"),
            width=D(width), confirm_duplicate=True, **fields)

    def order_on(self, material, entry=None, **kwargs):
        return entries.place_order(self.users["planner"], entry or self.listed, quantity=1000,
                                   unit="blanks", material=material, **kwargs)

    def approved(self, job):
        if job.current_revision.snapshot["plan"]["data_status"] == "computed":
            job = self.act("decide_trial", "manager", job, approve=True)
        job = self.act("submit", "planner", job)
        return self.act("approve", "methods", job)

    def release(self, job):
        return self.act("release", "methods", job)

    def refused(self, code, call, *args, **kwargs):
        with self.assertRaises(ServiceError) as caught:
            call(*args, **kwargs)
        self.assertEqual(caught.exception.code, code)

    def count(self, job):
        return job.current_revision.snapshot["plan"]["result"]["pieces_per_sheet"]


class OtherArticleTests(OtherArticleCase):
    def test_bundle_keeps_the_entry_code_and_wording(self):  # TC-75
        material = self.material()
        job = self.order_on(material)
        revision = job.current_revision
        self.assertEqual((revision.sheet.raw_material, self.count(job)), (material, 36))
        self.assertEqual(revision.psf_code, self.listed.article_code)
        self.assertEqual(revision.snapshot["designation"], self.listed.designation)
        self.assertEqual(revision.entry_link.entry, self.listed)
        self.assertIn("W-COUNT 32 36", warning_texts(revision.snapshot))
        validate_material(self.users["methods"], material)
        job = self.approved(job)
        self.refused("E-DECLARED", self.release, job)
        job = self.act("revise", "planner", job, quantity=2000)
        self.assertEqual(job.current_revision.entry_link.entry, self.listed)

    def test_trimmed_coil_gets_one_sheet(self):
        material = self.material("coil", 962)
        margins = {"margin_mode": "both", "margin_left": D(5), "margin_right": D(5)}
        job = self.order_on(material, **margins)
        sheet = job.current_revision.sheet
        self.assertEqual((sheet.raw_material, sheet.width, sheet.dimension_code),
                         (material, D(952), self.listed.sheet.dimension_code))
        self.assertEqual(job.current_revision.psf_code, self.listed.article_code)
        self.assertEqual(self.order_on(material, **margins).current_revision.sheet, sheet)
        job = self.approved(job)
        self.refused("E-DRAFT", self.release, job)  # the article
        validate_material(self.users["methods"], material)
        self.assertEqual(self.release(job).status, "released")

    def test_another_size_or_steel_is_refused(self):
        before = Sheet.objects.count(), OrderEntry.objects.count()
        for material in (self.material("coil", 962), self.material(sheet_length=D(930))):
            sheets = Sheet.objects.count()
            self.refused("E-INPUT", self.order_on, material)
            self.assertEqual(Sheet.objects.count(), sheets)
        self.assertEqual(OrderEntry.objects.count(), before[1])

    def test_validating_a_draft_entry_activates_its_other_coil_sheets(self):
        entry = self.save(self.body(sheet_length=D(1100)))
        material = self.material("coil")
        sheet = self.order_on(material, entry).current_revision.sheet
        self.assertNotEqual(sheet, entry.sheet)
        self.assertEqual(sheet.status, "draft")
        entry = entries.validate_entry(self.users["methods"], entry)
        sheet.refresh_from_db()
        self.assertEqual((sheet.status, sheet.dimension_code),
                         ("active", entry.sheet.dimension_code))


class VariantTests(OtherArticleCase):
    def variant(self, material, params=TRIM, confirmed=True, role="planner"):
        return entries.save_variant(self.users[role], self.listed, material, params,
                                    confirmed=confirmed)

    def test_variant_gives_the_declared_count_on_that_bundle_only(self):  # TC-82
        material = self.material()
        before = self.approved(self.order_on(material))  # 36, mismatch
        total = PsfEntry.objects.count()
        variant = self.variant(material)
        self.assertEqual(PsfEntry.objects.count(), total)

        job = self.order_on(material)
        self.assertEqual(self.count(job), 32)
        self.assertEqual(job.current_revision.template, variant.template)
        self.assertEqual(job.current_revision.psf_code, self.listed.article_code)
        texts = warning_texts(job.current_revision.snapshot)
        self.assertFalse(any(t.startswith("W-COUNT") for t in texts))
        self.assertEqual(self.count(self.order(self.listed)), 36)  # the coil

        job = self.approved(job)
        validate_material(self.users["methods"], material)
        self.refused("E-DRAFT", self.release, job)  # the variant
        self.refused("E-ROLE", entries.validate_variant, self.users["planner"], variant)
        entries.validate_variant(self.users["methods"], variant)
        self.refused("E-STATE", entries.validate_variant, self.users["methods"], variant)
        self.assertEqual(self.release(job).status, "released")

        before = self.act("revise", "planner", before)  # the older plan, recalculated
        before = self.act("calculate_job", "planner", before)
        self.assertEqual(self.count(before), 32)

    def test_refused_variant_saves_nothing(self):
        material = self.material()
        counts = LayoutTemplate.objects.count, LayoutVariant.objects.count
        before = [c() for c in counts]
        self.refused("E-DECLARED", self.variant, material, {"t1": D("2.6")})
        self.refused("E-CONFIRM", self.variant, material, confirmed=False)
        self.refused("E-ROLE", self.variant, material, role="viewer")
        self.refused("E-INPUT", self.variant, material, {})
        self.refused("E-INPUT", self.variant, self.listed.sheet.raw_material)
        self.refused("E-INPUT", self.variant,
                     self.material(declared_count=None, declared_product=None))
        self.assertEqual([c() for c in counts], before)

    def test_saving_again_replaces_the_variant(self):
        material = self.material()
        first = self.variant(material).template
        second = self.variant(material, {"t1": D(4)}).template
        self.assertEqual(LayoutVariant.objects.get().template, second)
        self.assertEqual(second.version, first.version + 1)
        self.assertEqual(self.order_on(material).current_revision.template, second)
