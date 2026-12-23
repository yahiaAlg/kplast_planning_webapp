from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from core.models import AuditLog
from core.tests.stubs import stub_templates
from estimation import urls
from estimation.models import ConsumptionRate, Estimate, Machine, MachineProfile, UnitPrice
from estimation.tests import test_estimation

PAGES = ("estimate_list", "estimate_form", "estimate_detail", "estimate_print", "rate_list",
         "price_list", "machine_list", "machine_detail", "form")


@stub_templates(*[f"estimation/{n}.html" for n in PAGES])
class EstimationViewTests(TestCase):
    setUpTestData = classmethod(test_estimation.EstimationTests.setUpTestData.__func__)

    def login(self, role):
        user = User.objects.filter(username=role).first() or User.objects.create_user(role)
        user.profile.role = role
        user.profile.save()
        self.client.force_login(user)

    def url(self, name, *args):
        return reverse(f"estimation:{name}", args=args)

    def post_estimate(self, **row):
        data = {"name": "B", "shifts": 2, "hours_per_shift": "7", "days_per_month": 22,
                "efficiency": "0.8", "demand-TOTAL_FORMS": 1, "demand-INITIAL_FORMS": 0}
        row = {"month": "2027-01", "can_format": self.can.pk, "cans": 8_000_000, **row}
        data.update({f"demand-0-{k}": v for k, v in row.items()})
        return self.client.post(self.url("estimate_create"), data)

    def test_estimate_pages_and_exports(self):
        self.login("planner")
        self.assertEqual(self.client.get(self.url("estimate_create")).status_code, 200)
        response = self.post_estimate()
        estimate = Estimate.objects.get()
        self.assertRedirects(response, self.url("estimate_detail", estimate.pk),
                             fetch_redirect_response=False)
        self.login("viewer")
        page = self.client.get(self.url("estimate_list")).context["page_obj"]
        detail = self.client.get(self.url("estimate_detail", estimate.pk)).context
        self.assertEqual(page[0].total, detail["total"])
        self.assertAlmostEqual(sum(d["data"][0] for d in detail["chart"]["datasets"]),
                               float(detail["total"]), places=1)
        printed = self.client.get(self.url("estimate_print", estimate.pk))
        self.assertIn("company", printed.context)
        text = self.client.get(self.url("estimate_csv", estimate.pk)).content.decode("utf-8-sig")
        self.assertIn(";10824,000000;kg;", text)
        self.assertIn(";277,8;0,902", text)
        self.assertEqual(AuditLog.objects.filter(action__startswith="export_estimate").count(), 2)
        self.assertEqual(self.post_estimate().status_code, 403)

    def test_pinning_and_used_versions(self):
        self.login("planner")
        form = self.client.get(self.url("estimate_create")).context["form"]
        for name in ("rates", "prices", "profiles"):
            labels = [label for _pk, label in form.fields[name].choices]
            self.assertEqual(len(labels), len(set(labels)), name)
        price = UnitPrice.objects.get(material="copper_wire")
        self.post_estimate()
        price.amount += 1
        price.save()  # an active record: becomes version 2
        estimate = Estimate.objects.get()
        lines = self.client.get(self.url("estimate_detail", estimate.pk)).context["lines"]
        line = next(x for x in lines if x.material == "copper_wire")
        self.assertEqual((line.price_version, price.version), (1, 2))
        self.assertEqual(line.price, price.amount - 1)

    def test_refused_estimate(self):
        self.login("planner")
        self.assertEqual(self.post_estimate(cans=0).status_code, 400)
        response = self.post_estimate(top_source="stamped")  # TC-53
        self.assertEqual(response.status_code, 422)
        self.assertTrue(response.context["form"].non_field_errors())
        self.assertFalse(Estimate.objects.exists())

    def test_edit_rights(self):
        rate = ConsumptionRate.objects.first()
        price = UnitPrice.objects.first()
        for role, rates, prices in (("methods", 200, 403), ("purchasing", 403, 200),
                                    ("planner", 403, 403)):
            self.login(role)
            for name, pk, expected in (("rate_edit", rate.pk, rates),
                                       ("price_edit", price.pk, prices)):
                self.assertEqual(self.client.get(self.url(name, pk)).status_code, expected)
            for name in ("rate_list", "price_list", "machine_list"):
                self.assertEqual(self.client.get(self.url(name)).status_code, 200)

    def test_every_route_renders(self):
        self.login("admin")
        self.post_estimate()
        machine, estimate = Machine.objects.first(), Estimate.objects.get()
        keys = {"estimate_detail": estimate.pk, "estimate_print": estimate.pk,
                "estimate_csv": estimate.pk, "rate_edit": ConsumptionRate.objects.first().pk,
                "price_edit": UnitPrice.objects.first().pk, "machine_detail": machine.pk,
                "machine_edit": machine.pk, "profile_create": machine.pk,
                "profile_edit": machine.profiles.get().pk}
        for pattern in urls.urlpatterns:
            args = [keys[pattern.name]] if pattern.name in keys else []
            with self.subTest(pattern.name):
                response = self.client.get(self.url(pattern.name, *args))
                self.assertEqual(response.status_code, 200)

    def test_price_and_machine_forms(self):
        self.login("admin")
        data = {"material": "compound", "unit": "kg", "amount": "900", "currency": "dzd",
                "source": "x", "effective_from": "2026-12-01", "status": "active"}
        self.assertRedirects(self.client.post(self.url("price_create"), data),
                             self.url("price_list"), fetch_redirect_response=False)
        price = UnitPrice.objects.get(material="compound")
        self.client.post(self.url("price_edit", price.pk), {**data, "amount": "950"})
        price.refresh_from_db()
        self.assertEqual((price.amount, price.version), (950, 2))
        bad = self.client.post(self.url("price_create"), {**data, "unit": "pc"})
        self.assertEqual(bad.status_code, 400)

        self.client.post(self.url("machine_create"), {
            "kind": "shear", "name": "M2", "operation": "cut", "status": "active", "limits": ""})
        machine = Machine.objects.get(name="M2")
        other = Machine.objects.get(name="Hengli")
        profile = {"machine": other.pk, "name": "mesuré", "source": "essai", "unit": "",
                   "origin": "measured", "status": "active", "is_default": "on",
                   "speeds": '{"cuts_per_min": 50, "m_per_min": 40}'}
        response = self.client.post(self.url("profile_create", machine.pk), profile)
        self.assertRedirects(response, self.url("machine_detail", machine.pk),
                             fetch_redirect_response=False)  # the posted machine is ignored
        self.assertEqual(MachineProfile.objects.get(name="mesuré").machine, machine)
        second = self.client.post(self.url("profile_create", machine.pk),
                                  {**profile, "name": "autre"})  # one default per machine
        self.assertEqual(second.status_code, 400)
