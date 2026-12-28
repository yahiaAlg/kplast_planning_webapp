"""The Administrator's unblock page (FS §6.5, TC-81)."""
from django.urls import reverse

from core.tests.stubs import stub_templates
from cutting import services
from cutting.models import CountUnblock
from cutting.tests import test_release  # the module, so its tests are not collected twice
from cutting.tests.test_entries import EntryCase

Case = test_release.ReleaseTests


@stub_templates("cutting/job_detail.html", "cutting/job_unblock.html", "403.html")
class UnblockViewTests(EntryCase):
    approved, validate, bundle_entry, blocked = (
        Case.approved, Case.validate, Case.bundle_entry, Case.blocked)

    def url(self, job, name="job_unblock"):
        return reverse(f"cutting:{name}", args=[job.pk])

    def post(self, job, reason):
        return self.client.post(
            self.url(job), {"reason": reason, "lock_version": job.lock_version})

    def test_admin_sees_both_counts_then_releases(self):
        _material, job = self.blocked()
        self.client.force_login(self.users["methods"])
        self.assertEqual(self.client.get(self.url(job)).status_code, 403)
        self.assertFalse(self.client.get(self.url(job, "job_detail")).context["can_unblock"])

        self.client.force_login(self.users["admin"])
        self.assertTrue(self.client.get(self.url(job, "job_detail")).context["can_unblock"])
        difference = self.client.get(self.url(job)).context["difference"]
        self.assertEqual((difference["sheets"], difference["sheets_declared"]), (28, 32))
        self.assertEqual(self.post(job, "  ").status_code, 400)
        self.assertFalse(CountUnblock.objects.exists())

        self.assertRedirects(self.post(job, "Compté à l'atelier"), self.url(job, "job_detail"),
                             fetch_redirect_response=False)
        job.refresh_from_db()
        self.assertEqual(job.status, "released")
        self.assertRedirects(self.client.get(self.url(job)), self.url(job, "job_detail"),
                             fetch_redirect_response=False)
        response = self.post(job, "encore")
        self.assertEqual((response.status_code, response.context["difference"]), (409, None))

class UnblockPrintTests(EntryCase):  # the real print templates, so no stubs
    approved, validate, bundle_entry, blocked = (
        Case.approved, Case.validate, Case.bundle_entry, Case.blocked)

    def test_prints_give_the_reason_and_the_catalogue_version(self):  # TC-81, TC-79
        _material, job = self.blocked()
        self.client.force_login(self.users["admin"])

        def page(name):
            url = reverse(f"cutting:{name}", args=[job.pk, 1])
            return self.client.get(url).content.decode("utf-8-sig")

        self.assertNotIn("Lancement débloqué", page("plan_print") + page("summary_csv"))
        services.release_unblocked(
            self.users["admin"], job, job.lock_version, "Compté à l'atelier")
        for name in ("plan_print", "summary_print"):
            self.assertIn("Compté à l&#x27;atelier", page(name))
        self.assertIn("Compté à l'atelier", page("summary_csv"))
        snapshot = job.current_revision.snapshot
        label = f'{snapshot["psf_code"]} (catalogue v{snapshot["catalogue_version"]})'
        for name in ("plan_print", "comparison_print", "trail_print"):
            self.assertIn(label, page(name))



class UnblockScreenTests(EntryCase):
    """The same page with the real templates (step 7d)."""
    approved, validate, bundle_entry, blocked = (
        Case.approved, Case.validate, Case.bundle_entry, Case.blocked)

    def test_page_shows_both_counts_and_is_linked(self):
        _material, job = self.blocked()
        self.client.force_login(self.users["admin"])
        url = reverse("cutting:job_unblock", args=[job.pk])
        self.assertContains(self.client.get(reverse("cutting:job_detail", args=[job.pk])), url)
        response = self.client.get(url)
        for text in ("<td>28</td>", "<td>32</td>", 'name="reason"', 'name="lock_version"'):
            self.assertContains(response, text)
