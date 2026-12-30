from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.db import DatabaseError, connection, transaction
from django.contrib import admin
from django.contrib.auth.models import User
from django.test import TestCase, TransactionTestCase
from django.urls import reverse

from core.models import AuditLog, CompanyInformation
from cutting.tests import test_services
from estimation.models import Estimate, MachineProfile, UnitPrice
from estimation.services import run_estimate
from estimation.tests import test_estimation
from refdata.models import CanFormat, CatalogueVersion, RegisterItem, Sheet


def staff(role):
    user = User.objects.filter(username=role).first() or User.objects.create_user(role)
    user.is_staff = True
    user.save()
    user.profile.role = role
    user.profile.save()
    return user


class AdminPages:
    """Every page of every registered model that has a record."""

    def url(self, model, page, *args):
        return reverse(f"admin:{model._meta.app_label}_{model._meta.model_name}_{page}",
                       args=args)

    def render_all(self, user, may_add):
        self.client.force_login(user)
        rendered = set()
        for model, model_admin in admin.site._registry.items():
            record = model._default_manager.first()
            if record is None or model in (User, CompanyInformation):
                continue
            with self.subTest(model._meta.label, user=user.username):
                self.assertEqual(self.client.get(self.url(model, "changelist")).status_code, 200)
                self.assertEqual(
                    self.client.get(self.url(model, "change", record.pk)).status_code, 200)
                if may_add is not None:
                    status = self.client.get(self.url(model, "add")).status_code
                    self.assertEqual(status == 200, may_add(model_admin), status)
            rendered.add(model.__name__)
        return rendered


class AdminRoleTests(AdminPages, TestCase):
    setUpTestData = classmethod(test_estimation.EstimationTests.setUpTestData.__func__)

    def test_pages_follow_the_role_matrix(self):
        run_estimate(self.user, name="B", demand=[
            {"month": test_estimation.date(2027, 1, 1), "can_format": self.can, "cans": 1000}])
        boss = User.objects.create_superuser("boss", "b@x.dz", "x")
        rendered = self.render_all(boss, lambda a: a.can_add)
        self.assertLess({"Sheet", "CanFormat", "LayoutTemplate", "Estimate", "MachineProfile",
                         "AuditLog", "CatalogueVersion"}, rendered)
        self.render_all(staff("viewer"), lambda a: False)
        self.render_all(staff("methods"),
                        lambda a: a.edit_capability == "edit_reference")
        self.render_all(staff("purchasing"), lambda a: a.edit_capability == "edit_prices")

    def test_admin_delete_is_confirmed_and_journal_is_editable(self):
        self.client.force_login(User.objects.create_superuser("boss", "b@x.dz", "x"))
        sheet = Sheet.objects.create(internal_id="D", nature="1", thickness=1, profile="rect",
                                     width=1, length=1)
        self.assertRedirects(
            self.client.get(self.url(Sheet, "delete", sheet.pk)),
            reverse("core:record_delete", args=["refdata.sheet", sheet.pk]))
        entry = AuditLog.objects.first()
        data = {"user": "", "action": "x", "entity": entry.entity, "entity_id": "1",
                "before": "null", "after": "null"}
        self.assertEqual(self.client.post(self.url(AuditLog, "change", entry.pk), data).status_code,
                         302)
        self.assertEqual(AuditLog.objects.get(pk=entry.pk).action, "x")
        with self.assertRaises(ValidationError):  # still locked outside the admin
            AuditLog.objects.all().delete()
        with self.assertRaises(DatabaseError), transaction.atomic(), connection.cursor() as c:
            c.execute("DELETE FROM core_auditlog")
        self.client.post(self.url(AuditLog, "delete", entry.pk), {"post": "yes"})
        self.assertFalse(AuditLog.objects.filter(pk=entry.pk).exists())
        self.client.post(self.url(AuditLog, "changelist"), {
            "action": "delete_selected", "post": "yes",
            "_selected_action": list(AuditLog.objects.values_list("pk", flat=True))})
        self.assertFalse(AuditLog.objects.exists())


    def test_edit_applies_app_rules_and_versions(self):
        self.client.force_login(staff("methods"))
        sheet = Sheet.objects.get(internal_id="SH-B101")
        data = {"internal_id": sheet.internal_id, "nature": "1", "thickness": "0.170",
                "profile": "rect", "width": "", "length": "926", "status": "active"}
        url = self.url(Sheet, "change", sheet.pk)
        self.assertEqual(self.client.post(url, data).status_code, 200)  # width missing
        self.assertEqual(self.client.post(url, {**data, "width": "952"}).status_code, 302)
        sheet.refresh_from_db()
        self.assertEqual(sheet.version, 2)
        profile = MachineProfile.objects.first()
        page = self.client.get(self.url(MachineProfile, "change", profile.pk))
        self.assertTrue(page.context["adminform"].form.fields["machine"].disabled)

    def test_catalogue_entries_lock_on_publication(self):
        self.client.force_login(staff("methods"))
        data = {"number": 2, "notes": "", "_save": ""}
        for prefix in ("dimensioncodes", "cutreferences"):
            data.update({f"{prefix}-TOTAL_FORMS": 0, f"{prefix}-INITIAL_FORMS": 0})
        data.update({"dimensioncodes-TOTAL_FORMS": 1, "dimensioncodes-0-code": "11",
                     "dimensioncodes-0-label": "x"})
        response = self.client.post(self.url(CatalogueVersion, "add"), data)
        self.assertEqual(response.status_code, 302)
        version = CatalogueVersion.objects.get(number=2)
        self.assertEqual(version.dimensioncodes.count(), 1)
        version.published_at = version.created_at
        version.save()
        url = self.url(CatalogueVersion, "change", version.pk)
        self.assertEqual(self.client.get(url).status_code, 200)
        self.assertEqual(self.client.post(url, data).status_code, 403)

    def test_users(self):
        self.client.force_login(staff("methods"))
        self.assertEqual(self.client.get(self.url(User, "changelist")).status_code, 403)
        boss = User.objects.create_superuser("boss", "b@x.dz", "x")
        self.client.force_login(staff("admin"))
        password = "Zq7!vN2#pL9@wX"
        response = self.client.post(self.url(User, "add"), {
            "username": "new", "password1": password, "password2": password,
            "usable_password": "true"})
        self.assertEqual(response.status_code, 302)
        new = User.objects.get(username="new")
        self.assertEqual(new.profile.role, "viewer")  # one profile, made by the signal
        page = self.client.get(self.url(User, "change", new.pk))
        self.assertEqual(page.status_code, 200)
        self.assertNotIn("is_superuser", page.context["adminform"].form.fields)
        self.assertEqual(self.client.post(self.url(User, "change", boss.pk)).status_code, 403)

    def test_company_singleton(self):
        self.client.force_login(staff("viewer"))
        listing = self.url(CompanyInformation, "changelist")
        self.assertEqual(self.client.get(listing).status_code, 403)
        self.assertFalse(CompanyInformation.objects.exists())
        self.client.force_login(staff("admin"))
        response = self.client.get(listing, follow=True)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(CompanyInformation.objects.count(), 1)
        self.assertEqual(self.client.get(self.url(CompanyInformation, "add")).status_code, 403)


class AdminWorkflowTests(AdminPages, TestCase):
    setUpTestData = classmethod(test_services.WorkflowTests.setUpTestData.__func__)
    calculated = test_services.WorkflowTests.calculated
    act = test_services.WorkflowTests.act

    def test_plans_are_not_typed_in_the_admin(self):
        self.calculated()
        boss = User.objects.create_superuser("boss", "b@x.dz", "x")
        rendered = self.render_all(boss, None)
        self.assertLess({"CuttingJob", "PlanRevision", "SourceDocument"}, rendered)
        for model, model_admin in admin.site._registry.items():
            if model._meta.app_label == "cutting":
                self.assertEqual(self.client.get(self.url(model, "add")).status_code, 403)


class AdminFormTests(AdminPages, TestCase):
    def test_register_item_is_viewable_and_editable(self):
        RegisterItem.objects.create(ref="V-01", source="drawing")
        self.render_all(User.objects.create_superuser("boss", "b@x.dz", "x"), lambda a: a.can_add)
        self.render_all(staff("viewer"), lambda a: False)

    def test_active_format_needs_its_parts(self):
        self.client.force_login(staff("methods"))
        data = {"name": "F", "type": "3P", "line_speed": "", "status": "active",
                "parts-TOTAL_FORMS": 0, "parts-INITIAL_FORMS": 0}
        response = self.client.post(self.url(CanFormat, "add"), data)
        self.assertEqual(response.status_code, 200)
        self.assertFalse(CanFormat.objects.exists())

    def test_localised_date(self):
        self.client.force_login(staff("purchasing"))
        response = self.client.post(self.url(UnitPrice, "add"), {
            "material": "compound", "unit": "kg", "amount": "900", "currency": "DZD",
            "source": "x", "effective_from": "01/12/2026", "status": "draft"})
        self.assertEqual(response.status_code, 302)
        self.assertEqual(str(UnitPrice.objects.get().effective_from), "2026-12-01")


class FlushTests(TransactionTestCase):  # PostgreSQL cannot TRUNCATE inside a TestCase
    def test_flush_empties_the_journal(self):
        User.objects.create_superuser("boss", "b@x.dz", "x")
        self.assertTrue(AuditLog.objects.exists())
        call_command("flush", interactive=False, verbosity=0)
        self.assertFalse(AuditLog.objects.exists())
