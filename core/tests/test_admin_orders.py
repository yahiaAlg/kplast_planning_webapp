"""Admin pages of the 3.3 models (TODO step 11)."""
from django.contrib import admin
from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from core.models import AuditLog, PurgeLock
from core.tests.test_admin import AdminPages, staff
from cutting.models import CountUnblock, DismissedNotice, OrderEntry
from cutting.tests.test_entries import EntryCase
from cutting.tests.test_variant import OtherArticleCase
from refdata.services import validate_material
from refdata.models import (CatalogueVersion, FormerCode, LayoutTemplate, LayoutVariant, PsfEntry, RawMaterial,
                            Sheet)

APP_WRITTEN = (FormerCode, LayoutVariant, OrderEntry, CountUnblock, DismissedNotice)


def coil(**extra):
    return {"supply_form": "coil", "article_code": "", "description": "", "nature": "1",
            "grade": "TH550", "thickness": "0.21", "width": "700", "sheet_length": "",
            "profile": "", "scroll_depth": "", "sheets_per_bundle": "", "declared_count": "",
            "declared_product": "", "hs_code": "", **extra}


class ArticleAdminTests(AdminPages, TestCase):
    def add(self, data):
        return self.client.post(self.url(RawMaterial, "add"), data)

    def test_add_is_a_draft_with_the_bundle_sheet(self):
        self.client.force_login(staff("methods"))
        bundle = coil(supply_form="bundle", sheet_length="800", profile="rect")
        self.assertEqual(self.add(bundle).status_code, 302)
        material = RawMaterial.objects.get(width=700)
        self.assertEqual(material.status, "draft")
        self.assertEqual(material.designation, "Fer Blanc Nu F 0,21x700x800mm")
        self.assertEqual(material.sheets.get().internal_id, f"SH-F-{material.pk}")

        page = self.add(bundle)  # same article: shown before it is accepted
        self.assertEqual(page.status_code, 200)
        self.assertContains(page, "Un article identique existe déjà")
        self.assertEqual(self.add({**bundle, "confirm_duplicate": "on"}).status_code, 302)
        self.assertEqual(RawMaterial.objects.filter(width=700).count(), 2)

    def test_edit_keeps_the_figures_of_an_article_with_sheets(self):
        self.client.force_login(staff("methods"))
        self.add(coil(supply_form="bundle", sheet_length="800", profile="rect"))
        material = RawMaterial.objects.get(width=700)
        url = self.url(RawMaterial, "change", material.pk)
        response = self.client.post(url, coil(supply_form="bundle", sheet_length="800",
                                              profile="rect", width="900", grade="TH580"))
        self.assertEqual(response.status_code, 302)
        material.refresh_from_db()
        self.assertEqual((material.width, material.grade), (700, "TH580"))

    def test_viewer_reads_only(self):
        self.client.force_login(staff("methods"))
        self.add(coil())
        material = RawMaterial.objects.get(width=700)
        self.client.force_login(staff("viewer"))
        url = self.url(RawMaterial, "change", material.pk)
        self.assertNotContains(self.client.get(url), "confirm_duplicate")
        self.assertEqual(self.client.post(url, coil(grade="TH580")).status_code, 403)

    def test_sheet_article_and_margins(self):
        self.client.force_login(staff("methods"))
        self.add(coil())
        material = RawMaterial.objects.get(width=700)
        data = {"internal_id": "M", "nature": "1", "thickness": "0.21", "profile": "rect",
                "width": "690", "length": "800", "status": "draft",
                "raw_material": material.pk, "margin_mode": "both", "margin_percent": "",
                "margin_left": "5", "margin_right": "5"}
        add = self.url(Sheet, "add")
        self.assertContains(self.client.post(add, {**data, "width": "700"}),
                            "La feuille doit garder")
        self.assertEqual(self.client.post(add, data).status_code, 302)
        sheet = Sheet.objects.get(internal_id="M")
        self.assertEqual((sheet.raw_material, sheet.margin_left), (material, 5))
        plain = {**data, "internal_id": "P", "width": "700", "margin_mode": "",
                 "margin_left": "", "margin_right": ""}
        self.assertEqual(self.client.post(add, plain).status_code, 302)
        self.assertEqual(Sheet.objects.get(internal_id="P").margin_mode, "none")


class EntryAdminTests(AdminPages, TestCase):
    fixtures = EntryCase.fixtures
    setUpTestData = classmethod(EntryCase.setUpTestData.__func__)

    def setUp(self):
        self.boss = User.objects.create_superuser("boss", "b@x.dz", "x")
        self.entry = PsfEntry.objects.order_by("pk").first()

    def test_pages_and_former_code_search(self):
        version = self.entry.product.cut_reference.version
        FormerCode.objects.create(entry=self.entry, code="D99999999", catalogue_version=version)
        self.client.force_login(self.boss)
        for model in (PsfEntry, *APP_WRITTEN):
            with self.subTest(model.__name__):
                self.assertEqual(
                    self.client.get(self.url(model, "changelist")).status_code, 200)
                self.assertEqual(self.client.get(self.url(model, "add")).status_code, 403)
        page = self.client.get(self.url(PsfEntry, "changelist"), {"q": "D99999999"})
        self.assertEqual(page.context["cl"].result_count, 1)
        former = FormerCode.objects.get()
        url = self.url(FormerCode, "change", former.pk)
        self.assertRedirects(
            self.client.get(self.url(FormerCode, "delete", former.pk)),
            reverse("core:record_delete", args=["refdata.formercode", former.pk]))
        self.client.force_login(staff("methods"))
        self.assertEqual(self.client.get(url).status_code, 200)
        self.assertEqual(self.client.post(url, {"code": "1"}).status_code, 403)

    def test_only_the_admin_retypes_an_entry(self):
        url = self.url(PsfEntry, "change", self.entry.pk)
        self.client.force_login(staff("methods"))
        self.assertEqual(self.client.get(url).status_code, 200)
        self.assertEqual(self.client.post(url, {"designation": "x"}).status_code, 403)
        self.client.force_login(self.boss)
        page = self.client.get(url)
        self.assertEqual(list(page.context["adminform"].form.fields),
                         ["article_code", "designation"])
        response = self.client.post(url, {
            "article_code": self.entry.article_code, "designation": "Corrigée",
            "status": "archived"})
        self.assertEqual(response.status_code, 302)
        changed = PsfEntry.objects.get(pk=self.entry.pk)
        self.assertEqual((changed.designation, changed.status),
                         ("Corrigée", self.entry.status))

    def test_the_admin_edits_a_variant_and_is_told_its_effect(self):
        self.client.force_login(self.boss)
        self.client.post(self.url(RawMaterial, "add"), coil(
            supply_form="bundle", sheet_length="800", profile="rect"))
        material = RawMaterial.objects.get(width=700)
        template = LayoutTemplate.objects.filter(product=self.entry.product).first()
        variant = LayoutVariant.objects.create(entry=self.entry, raw_material=material,
                                               template=template)
        url = self.url(LayoutVariant, "change", variant.pk)
        self.assertContains(self.client.get(url), "utilisent ce gabarit")
        data = {"entry": self.entry.pk, "raw_material": material.pk, "template": template.pk}
        refused = self.client.post(url, data)  # not a template of this bundle's sheet
        self.assertContains(refused, "Le gabarit ne correspond pas")

    def test_every_new_model_has_a_page(self):
        for model in (RawMaterial, PsfEntry, *APP_WRITTEN):
            self.assertIn(model, admin.site._registry)


class LinkAdminTests(OtherArticleCase):
    """Order entries, unblockings, hidden notices and former codes, edited by the Admin."""

    def setUp(self):
        super().setUp()
        self.boss = User.objects.create_superuser("boss", "b@x.dz", "x")
        self.client.force_login(self.boss)

    def url(self, record):
        return reverse(f"admin:{record._meta.app_label}_{record._meta.model_name}_change",
                       args=[record.pk])

    def post(self, record, **data):
        response = self.client.post(self.url(record), data, follow=True)
        return response, [str(m) for m in response.context["messages"]]

    def opened(self, record):
        return " ".join(str(m) for m in self.client.get(self.url(record)).context["messages"])

    def validated(self, **fields):
        return validate_material(self.users["methods"], self.material(**fields))

    def released(self):
        job = self.release(self.approved(self.order_on(self.validated(declared_count=36))))
        return job.current_revision

    def test_a_released_link_needs_the_confirmation(self):
        link = self.released().entry_link
        other = PsfEntry.objects.exclude(pk=link.entry_id).order_by("pk").first()
        self.assertIn("Plan lancé", self.opened(link))
        response, _shown = self.post(link, entry=other.pk)
        self.assertContains(response, "confirmez la modification")
        self.assertEqual(OrderEntry.objects.get(pk=link.pk).entry_id, link.entry_id)
        _response, shown = self.post(link, entry=other.pk, confirm_released="on")
        self.assertEqual(OrderEntry.objects.get(pk=link.pk).entry_id, other.pk)
        self.assertTrue(any("ne sont pas celles du plan" in m for m in shown), shown)
        self.assertFalse(PurgeLock.objects.exists())
        self.assertTrue(AuditLog.objects.filter(action="update", entity__icontains="OrderEntry",
                                                entity_id=str(link.pk)).exists())
        with self.assertRaises(ValidationError):  # still locked outside this page
            OrderEntry.objects.get(pk=link.pk).save()

    def test_unblock_reason(self):
        job = self.approved(self.order_on(self.validated(declared_count=30)))
        self.users["boss"] = self.boss
        job = self.act("release_unblocked", "boss", job, reason="Mesuré")
        unblock = job.current_revision.count_unblock
        self.assertIn("réimpression", self.opened(unblock))
        _response, shown = self.post(unblock, reason="Compté à l'atelier",
                                     confirm_released="on")
        self.assertEqual(CountUnblock.objects.get(pk=unblock.pk).reason, "Compté à l'atelier")
        self.assertTrue(any("imprimés" in m for m in shown), shown)

    def test_former_code_and_hidden_notice_say_what_appears_and_disappears(self):
        job = self.order_on(self.material())
        revision = job.current_revision
        old = revision.psf_code
        version = self.listed.product.cut_reference.version
        later = CatalogueVersion.objects.create(number=version.number + 50,
                                                published_at=timezone.now())
        PsfEntry.objects.filter(pk=self.listed.pk).update(article_code="D99999999")
        former = FormerCode.objects.create(entry=self.listed, code="D88888888",
                                           catalogue_version=later)
        self.assertIn("aucun avis ne s'affiche", self.opened(former))  # nothing came after
        _response, shown = self.post(former, entry=self.listed.pk, code=old,
                                     catalogue_version=version.pk)
        self.assertTrue(any("affiché sur" in m and str(revision) in m for m in shown), shown)

        hidden = DismissedNotice.objects.create(former_code=former, revision=None,
                                                user=self.boss)
        self.assertIn("Masque l'avis", self.opened(hidden))
        _response, shown = self.post(hidden, former_code=former.pk, revision=revision.pk)
        self.assertTrue(any("retiré de" in m and str(revision) in m for m in shown), shown)
        self.assertTrue(any("affiché sur : entrée" in m for m in shown), shown)

    def test_other_roles_cannot_edit(self):
        link = self.order_on(self.material()).current_revision.entry_link
        self.client.force_login(staff("methods"))
        self.assertEqual(self.client.get(self.url(link)).status_code, 200)
        self.assertEqual(self.client.post(self.url(link), {"entry": link.entry_id}).status_code,
                         403)
