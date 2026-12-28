"""Workbook entries and register items V-39 to V-49 (FS §4.5, §5.6, §18)."""
import tempfile
from decimal import Decimal as D
from importlib import import_module
from types import SimpleNamespace

from django.apps import apps
from django.core.management import call_command
from django.db import connection
from django.test import TestCase, override_settings

from refdata import workbook
from refdata.models import CuttingProduct, PsfEntry, RegisterItem, Sheet

migration = import_module("refdata.migrations.0006_workbook_entries")
NEW = [f"V-{n}" for n in range(39, 50)]


def load():
    migration.load(apps, SimpleNamespace(connection=connection))


def entries():
    return sorted(PsfEntry.objects.values_list(
        "product__code", "sheet__internal_id", "template_id", "article_code", "designation",
        "origin", "status", "fingerprint"))


def register():
    return [(i.ref, i.source, i.original, i.conflicting, i.impact, i.applied, i.decision, i.status,
             sorted(s.internal_id for s in i.sheets.all()),
             sorted(p.code for p in i.products.all()))
            for i in RegisterItem.objects.filter(ref__in=NEW)]


class EmptyDatabaseTests(TestCase):
    def test_nothing_is_loaded(self):
        load()
        self.assertFalse(PsfEntry.objects.exists() or RegisterItem.objects.exists())


class WorkbookEntryTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        with tempfile.TemporaryDirectory() as media, override_settings(MEDIA_ROOT=media):
            call_command("seed_data", verbosity=0)

    def clear(self):
        # migration 0006 is history: it knows the figures from before the workbook took priority
        for key, old in (("SH-B106", {"width": D("996")}), ("SH-D65", {"thickness": D("0.17")}),
                         ("SH-E65-CR", {"thickness": D("0.20")}),
                         ("SH-E73-CR", {"thickness": D("0.19")}),
                         ("SH-O65", {"mean_width": D("997")}),
                         ("SH-O70", {"thickness": D("0.18"), "mean_width": D("1060")})):
            Sheet.objects.filter(internal_id=key).update(**old)
        for code, old in (("DP-END-52", {"blank_diameter": D("67.1")}),
                          ("DP-DRD-65", {"can_height": D("28.5")}),
                          ("DP-DRD-83", {"can_height": D("37")})):
            CuttingProduct.objects.filter(code=code).update(**old)
        PsfEntry.objects.all().delete()
        RegisterItem.objects.filter(ref__in=NEW).delete()

    def test_seed_holds_the_thirteen_lines(self):
        self.assertEqual(
            sorted(PsfEntry.objects.values_list(
                "product__code", "sheet__internal_id", "article_code", "designation")),
            sorted((r["product"], r["sheet"], r["code"], r["designation"]) for r in workbook.LINES))
        for entry in PsfEntry.objects.all():
            with self.subTest(entry.designation):
                self.assertEqual(entry.fingerprint, entry.dimension_set().fingerprint())
                self.assertEqual(entry.fingerprint,
                                 migration.dimensions(entry.sheet, entry.product).fingerprint())
                entry.full_clean()

    def test_loading_an_existing_database_matches_the_seed(self):
        def found():
            return (sorted(PsfEntry.objects.values_list(
                        "product__code", "sheet__internal_id", "article_code", "designation")),
                    sorted(RegisterItem.objects.values_list("ref", flat=True)))

        seeded = found()
        self.clear()
        load()
        self.assertEqual(found(), seeded)
        load()  # a second run adds nothing
        self.assertEqual(found(), seeded)

    def test_edited_records_get_no_entry(self):
        self.clear()
        Sheet.objects.filter(internal_id="SH-B52").update(length=D("1001"))
        CuttingProduct.objects.filter(code="DP-END-65").update(status="archived")
        load()
        loaded = set(PsfEntry.objects.values_list("product__code", flat=True))
        self.assertEqual(loaded, {r["product"] for r in workbook.LINES} - {"FP-52-73", "DP-END-65"})
