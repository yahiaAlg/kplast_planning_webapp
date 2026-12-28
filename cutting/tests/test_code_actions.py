"""Former-code notices on the pages and their actions (FS §5.9, TC-79)."""
from django.urls import reverse

from core.tests.stubs import stub_templates
from cutting.tests import test_notices  # the module, so its tests are not collected twice
from cutting.tests.test_variant import OtherArticleCase

Case = test_notices.CodeNoticeTests


@stub_templates(*[f"cutting/{n}.html" for n in (
    "job_detail", "job_list", "entry_list", "entry_detail")], "403.html")
class CodeActionViewTests(OtherArticleCase):
    validate, preview, publish_places = Case.validate, Case.preview, Case.publish_places
    setUp, shift = Case.setUp, Case.shift

    def page(self, name, *args, **query):
        return self.client.get(reverse(f"cutting:{name}", args=args), query).context

    def act_on(self, job, action):
        job.refresh_from_db()
        return self.client.post(reverse("cutting:job_code", args=[job.pk]),
                                {"action": action, "lock_version": job.lock_version})

    def former(self, job):
        return [n.former for n in self.page("job_detail", job.pk)["notices"]]

    def test_order_notice_and_update(self):
        job = self.order(self.moved)
        self.shift()
        self.client.force_login(self.users["planner"])
        self.assertEqual(self.former(job), ["D16110311"])
        listed, = self.page("job_list")["page_obj"]
        self.assertEqual([n.former for n in listed.notices], ["D16110311"])

        response = self.act_on(job, "transform")  # a calculated order is updated instead
        self.assertEqual(response.status_code, 409)
        self.assertEqual(self.act_on(job, "other").status_code, 400)
        self.assertRedirects(self.act_on(job, "update"), reverse(
            "cutting:job_detail", args=[job.pk]), fetch_redirect_response=False)
        self.assertEqual((self.former(job), job.current_revision.psf_code), ([], "D17110311"))

    def test_released_order_is_transformed(self):
        job = self.release(self.approved(self.order(self.moved)))
        self.shift()
        self.client.force_login(self.users["planner"])
        self.act_on(job, "transform")
        job.refresh_from_db()
        self.assertEqual((job.status, job.current_revision.rev), ("calculated", 2))
        self.assertEqual(self.page("job_detail", job.pk, rev=1)["notices"][0].actions, ())

    def test_keep_on_order_and_entry(self):
        job = self.order(self.moved)
        self.shift()
        entry_url = reverse("cutting:entry_keep_code", args=[self.moved.pk])
        self.client.force_login(self.users["viewer"])
        self.assertEqual(self.act_on(job, "keep").status_code, 403)
        self.assertEqual(self.client.post(entry_url).status_code, 403)

        self.client.force_login(self.users["planner"])
        self.act_on(job, "keep")
        self.assertEqual(self.former(job), [])
        found = [e for e in self.page("entry_list")["page_obj"] if e == self.moved]
        self.assertEqual(len(found[0].notices), 1)  # the entry's notice is kept apart
        self.client.post(entry_url)
        self.assertEqual(self.page("entry_detail", self.moved.pk)["notices"], [])
