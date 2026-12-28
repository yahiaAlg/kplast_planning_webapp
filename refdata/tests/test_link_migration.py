"""Migration 0004 on a database loaded before the raw material articles existed."""
from decimal import Decimal as D
from importlib import import_module
from types import SimpleNamespace

from django.db import connection
from django.db.migrations.loader import MigrationLoader
from django.test import TestCase

MIGRATION = "0004_link_sheets_to_coils"


class LinkSheetsTests(TestCase):
    """Runs the data step with its historical models. No schema rollback: the append-only
    audit log refuses the flush a TransactionTestCase would need."""

    def test_links_corrects_and_skips_edited_sheets(self):
        apps = MigrationLoader(connection).project_state(("refdata", MIGRATION)).apps
        Sheet = apps.get_model("refdata", "Sheet")

        def sheet(name, nature, thickness, height, **extra):
            return Sheet.objects.create(
                internal_id=name, nature=nature, thickness=D(thickness), profile="scroll",
                height=D(height), mean_width=D("981.2"), status="active", **extra)
        sheet("SH-E65-CR", "2", ".19", "935")
        sheet("SH-O65", "1", ".18", "804.801")
        sheet("SH-E73", "1", ".19", "871")  # edited by a user

        link = import_module(f"refdata.migrations.{MIGRATION}").link
        editor = SimpleNamespace(connection=connection)
        link(apps, editor)
        link(apps, editor)  # a second run changes nothing
        self.assertEqual(apps.get_model("refdata", "RawMaterial").objects.count(), 2)
        corrected = Sheet.objects.get(internal_id="SH-E65-CR")
        self.assertEqual((corrected.thickness, corrected.version), (D("0.200"), 2))
        self.assertEqual(corrected.raw_material.designation, "Fer ECCS Nu B 0,20x935mm")
        eoe = Sheet.objects.get(internal_id="SH-O65")
        self.assertEqual((eoe.nature, eoe.margin_left, eoe.margin_right),
                         ("2", D("0.100"), D("0.099")))
        self.assertEqual(eoe.raw_material.designation, "Fer ECCS Nu B 0,18x805mm")
        self.assertEqual(eoe.raw_material.width - eoe.margin_left - eoe.margin_right,
                         eoe.height)
        self.assertIsNone(Sheet.objects.get(internal_id="SH-E73").raw_material_id)
