from django.contrib.auth.models import User
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse

from estimation.models import ConsumptionRate, Estimate, Machine, UnitPrice
from refdata.models import CanFormat


class EstimationTemplateTests(TestCase):
    def test_pages_and_a_posted_estimate_render(self):
        call_command("seed_data", verbosity=0)
        self.client.force_login(User.objects.create_superuser("boss", password="x"))
        data = {"name": "Janvier", "shifts": 2, "hours_per_shift": 7, "days_per_month": 22,
                "efficiency": "0.8", "demand-TOTAL_FORMS": 1, "demand-INITIAL_FORMS": 0,
                "demand-0-month": "2027-01", "demand-0-cans": 100000,
                "demand-0-can_format": CanFormat.objects.filter(status="active").first().pk}
        response = self.client.post(reverse("estimation:estimate_create"), data, follow=True)
        self.assertContains(response, 'id="cost"')
        estimate = Estimate.objects.get()
        self.assertContains(self.client.get(reverse("estimation:estimate_list")), "Janvier")
        machine = Machine.objects.filter(profiles__isnull=False).first()
        pages = [("estimate_create", []), ("rate_list", []), ("rate_create", []),
                 ("price_list", []), ("price_create", []), ("machine_list", []),
                 ("machine_create", []), ("machine_detail", [machine.pk]),
                 ("machine_edit", [machine.pk]), ("profile_create", [machine.pk]),
                 ("profile_edit", [machine.profiles.first().pk]),
                 ("rate_edit", [ConsumptionRate.objects.first().pk]),
                 ("price_edit", [UnitPrice.objects.first().pk]), ("estimate_detail", [estimate.pk])]
        for name, args in pages:
            with self.subTest(name):
                self.assertContains(self.client.get(reverse(f"estimation:{name}", args=args)), "<h1")
