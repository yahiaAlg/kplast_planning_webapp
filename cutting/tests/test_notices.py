"""Former-code and declared-count notices (FS §5.9, §6.5; TC-75, TC-79, TC-82)."""
from decimal import Decimal as D

from cutting import entries, notices, services
from cutting.models import DismissedNotice
from cutting.tests.test_entries import ValidationTests
from cutting.tests.test_variant import TRIM, OtherArticleCase
from refdata.models import CatalogueVersion
from refdata.services import correct_declared_count


class CodeNoticeTests(OtherArticleCase):
    validate = ValidationTests.validate
    preview = ValidationTests.preview
    publish_places = ValidationTests.publish_places

    def setUp(self):
        """16 is taken by an entry that the next one, between 15 and 16, moves to 17."""
        self.publish_places(c15=1100, c17=1300)
        self.moved = self.validate(self.save(self.body(sheet_length=D(1200))))

    def shift(self, length=1150):
        entry = self.save(self.body(sheet_length=D(length)))
        self.validate(entry, moves=self.preview(entry).moves)
        self.moved.refresh_from_db()

    def notice(self, job, role="planner", revision=None):
        found = notices.order_notices(self.users[role], revision or job.current_revision)
        return found[0] if found else None

    def test_released_plan_is_transformed(self):  # TC-79
        job = self.approved(self.order(self.moved))
        job = self.release(job)
        released = job.current_revision
        self.assertIsNone(self.notice(job))
        self.shift()

        notice = self.notice(job)
        latest = CatalogueVersion.objects.order_by("-number").first()
        self.assertEqual(
            (notice.former, notice.current, notice.catalogue_version, notice.actions),
            ("D16110311", "D17110311", latest.number, ("transform", "keep")))
        self.assertEqual(self.notice(job, "viewer").actions, ())
        self.refused("E-STATE", self.act, "update_code", "planner", job)
        job = self.act("transform_code", "planner", job)
        self.assertEqual((job.status, job.current_revision.rev), ("calculated", 2))
        self.assertEqual(job.current_revision.psf_code, "D17110311")
        self.assertEqual(job.current_revision.entry_link.entry, self.moved)
        self.assertIsNone(self.notice(job))
        released.refresh_from_db()
        self.assertEqual(released.psf_code, "D16110311")
        self.assertEqual(self.notice(job, revision=released).actions, ())  # information

    def test_calculated_order_is_updated(self):
        job = self.order(self.moved)
        self.shift()
        self.assertEqual(self.notice(job).actions, ("update", "keep"))
        self.refused("E-STATE", self.act, "transform_code", "planner", job)
        job = self.act("update_code", "planner", job)
        self.assertEqual((job.current_revision.rev, job.current_revision.psf_code),
                         (1, "D17110311"))
        self.assertIsNone(self.notice(job))
        self.refused("E-STATE", self.act, "update_code", "planner", job)

    def test_keeping_the_old_code_hides_the_notice_until_the_next_shift(self):
        job = self.order(self.moved)
        user = self.users["planner"]
        self.assertEqual(notices.entry_notices(user, self.moved), [])
        self.shift()
        entry_notice, = notices.entry_notices(user, self.moved)
        self.assertEqual((entry_notice.former, entry_notice.current, entry_notice.actions),
                         ("D16110311", "D17110311", ("keep",)))
        self.refused("E-ROLE", services.keep_code, self.users["viewer"], self.moved)
        services.keep_code(user, job.current_revision)
        self.assertIsNone(self.notice(job))
        self.assertEqual(len(notices.entry_notices(user, self.moved)), 1)  # kept apart
        services.keep_code(user, self.moved)
        services.keep_code(user, self.moved)
        self.assertEqual(notices.entry_notices(user, self.moved), [])
        self.assertEqual(DismissedNotice.objects.count(), 2)

        self.shift(1180)  # 17 moves to 18
        self.assertEqual((self.notice(job).former, self.notice(job).current),
                         ("D16110311", "D18110311"))
        self.assertEqual(notices.entry_notices(user, self.moved)[0].former, "D17110311")


class CountNoticeTests(OtherArticleCase):
    def article(self, material, role="planner"):
        material.refresh_from_db()
        return notices.material_notices(self.users[role], material)

    def order_notice(self, job, role="planner"):
        return notices.order_notices(self.users[role], job.current_revision)

    def test_mismatch_on_order_and_article(self):  # TC-75
        material = self.material()
        job = self.order_on(material)
        for notice, in (self.article(material), self.order_notice(job)):
            self.assertEqual((notice.declared, notice.computed, notice.actions),
                             (32, 36, ("correct_dimensions", "add_entry")))
        self.assertIn("correct_count", self.article(material, "methods")[0].actions)
        self.assertEqual(self.article(material, "viewer"), [])
        self.assertEqual(self.order_notice(job, "manager"), [])

        self.refused("E-ROLE", correct_declared_count, self.users["planner"], material, 36)
        self.refused("E-INPUT", correct_declared_count, self.users["methods"], material, 0)
        correct_declared_count(self.users["methods"], material, 36)
        self.assertEqual((self.article(material), self.order_notice(job)), ([], []))

    def test_variant_clears_the_warning(self):  # TC-82
        material = self.material()
        job = self.order_on(material)
        entries.save_variant(self.users["planner"], self.listed, material, TRIM, confirmed=True)
        self.assertEqual(self.article(material), [])
        self.assertEqual(len(self.order_notice(job)), 1)  # still calculated with 36
        job = self.act("calculate_job", "planner", job)
        self.assertEqual(self.order_notice(job), [])

    def test_entry_with_other_dimensions_clears_the_article_warning(self):
        material = self.material()
        other_can = dict(can_height=D(110), flan_height=D("114.1"))  # 32 too, another part
        for changes in (other_can, dict(can_height=D(101), flan_height=D(106))):
            self.assertEqual(len(self.article(material)), 1)
            self.save(self.body(**changes))
        self.assertEqual(self.article(material), [])

    def test_part_without_an_entry_uses_the_default_parameters(self):
        material = self.material(sheet_length=D(930))
        self.assertEqual(self.article(material)[0].computed, 36)
