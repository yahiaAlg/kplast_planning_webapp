from django.contrib.auth.models import User
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse

from cutting import services
from estimation.models import Estimate
from refdata.models import LayoutTemplate


class PrintAndSystemPageTests(TestCase):
    def test_print_pages_company_journal_and_errors(self):
        call_command("seed_data", verbosity=0)
        boss = User.objects.create_superuser("boss", password="x")
        self.client.force_login(boss)
        t = LayoutTemplate.objects.filter(validation="drawing", status="active").first()
        job = services.create_job(boss, product=t.product, sheet=t.sheet, strategy=t.strategy,
                                  quantity=1000, reject_allowance=0, unit="blanks")
        services.calculate_job(boss, job, job.lock_version)
        estimate = Estimate.objects.create(name="E", period_start="2027-01-01",
                                           period_end="2027-01-31", demand=[])
        urls = [reverse(f"cutting:{n}_print", args=[job.pk, 1])
                for n in ("plan", "summary", "comparison", "trail")]
        urls += [reverse("estimation:estimate_print", args=[estimate.pk]),
                 reverse("refdata:register_print"), reverse("core:company_information"),
                 reverse("core:audit_log")]
        for url in urls:
            with self.subTest(url):
                self.assertContains(self.client.get(url), "<h1")
        for url in urls[:4]:  # the title block is filled, not only the heading
            self.assertContains(self.client.get(url), f"{job.number} rév. 1")
        self.assertContains(self.client.get("/absent/"), "Page introuvable", status_code=404)
        self.client.force_login(User.objects.create_user("viewer"))
        self.assertContains(self.client.get(reverse("core:company_information")),
                            "Accès refusé", status_code=403)
