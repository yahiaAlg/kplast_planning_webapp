from django.contrib.auth.models import User
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse

from cutting import services
from refdata.models import LayoutTemplate


class JobTemplateTests(TestCase):
    def page(self, name, *args, text=""):
        response = self.client.get(reverse(f"cutting:{name}", args=args))
        self.assertContains(response, text or "<h1")

    def test_pages_render_through_the_workflow(self):
        call_command("seed_data", verbosity=0)
        user = User.objects.create_superuser("boss", password="x")
        self.client.force_login(user)
        t = LayoutTemplate.objects.filter(validation="drawing", status="active",
                                          product__geometry="rectangle").first()
        job = services.create_job(user, product=t.product, sheet=t.sheet, strategy=t.strategy,
                                  quantity=1000, reject_allowance=0, unit="blanks")
        self.page("job_create", text='id="job-form"')
        self.page("job_edit", job.pk, text='id="job-form"')
        self.page("job_detail", job.pk, text="Pas encore calculé")
        job = services.calculate_job(user, job, job.lock_version)
        self.page("job_detail", job.pk, text="<svg")
        for name in ("job_list", "plan_list", "report_list"):
            self.page(name, text=job.number)
        job = services.submit(user, job, job.lock_version)
        self.page("job_detail", job.pk, text="Rejeter")
        job = services.approve(user, job, job.lock_version, "")
        self.page("job_detail", job.pk, text="Lancer")
        self.page("job_revise", job.pk, text='id="job-form"')
