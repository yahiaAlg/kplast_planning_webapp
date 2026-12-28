"""The simplified drawing (FS §11.5; TC-68, TC-76)."""
from xml.etree import ElementTree

from django.urls import reverse
from django.utils import translation

from core.models import AuditLog
from cutting import entries
from cutting.drawing import render_simple
from cutting.explain import simple_figures, simple_table
from cutting.tests.test_entries import EntryCase
from refdata.models import PsfEntry

NS = "{http://www.w3.org/2000/svg}"


class SimpleDrawingTests(EntryCase):
    def body(self):
        return PsfEntry.objects.get(sheet__internal_id="SH-B101", product__can_height=101)

    def snapshot(self, entry):
        job = entries.place_order(self.users["planner"], entry, quantity=1000, unit="blanks")
        return job.current_revision.snapshot

    def table(self, snapshot):
        with translation.override("fr"):
            return {r["key"]: r["value"] for r in simple_table(snapshot)}

    def test_table_of_a_body_flan_in_workbook_order(self):
        values = self.table(self.snapshot(self.body()))
        self.assertEqual(list(values), [
            "can_height", "thickness", "width", "length", "density", "area", "sheet_mass",
            "flan_length", "flan_width", "band", "overlap", "count", "sheets", "mass",
            "utilization"])
        self.assertEqual(
            [values[k] for k in ("width", "length", "area", "sheet_mass", "flan_length",
                                 "flan_width", "band", "overlap", "count", "sheets",
                                 "utilization")],
            ["952", "926", "0,881552", "1,107", "105,1", "229,97", "2,5", "0,45", "36", "28",
             "98,7"])

    def test_table_of_a_double_flan_is_per_can(self):
        values = self.table(self.snapshot(
            PsfEntry.objects.filter(product__cans_per_blank=2).first()))
        self.assertEqual((values["flan_length"], values["count"]), ("32,6", "104"))

    def test_table_of_discs(self):
        values = self.table(self.snapshot(
            PsfEntry.objects.filter(sheet__profile="scroll").first()))
        self.assertIn("diameter", values)
        for key in ("flan_length", "flan_width", "band", "overlap"):
            self.assertNotIn(key, values)

    def test_table_shows_coil_margins_only_when_not_zero(self):
        snapshot = self.snapshot(self.body())
        self.assertNotIn("margins", self.table(snapshot))
        snapshot["references"]["sheet"].update(
            margin_mode="each", margin_left="4.000", margin_right="6.000")
        snapshot["references"]["raw_material"] = {"width": "962.000"}
        values = self.table(snapshot)
        self.assertEqual((values["coil_width"], values["margins"]), ("962", "4 + 6"))

    def draw(self, entry):
        job = entries.place_order(self.users["planner"], entry, quantity=1000, unit="blanks")
        snapshot = job.current_revision.snapshot
        with translation.override("fr"):
            root = ElementTree.fromstring(render_simple(snapshot, str(entry)))
        return root, [t.text for t in root.iter(f"{NS}text")]

    def pieces(self, root):
        return sum(e.get("class") == "blank" for e in root.iter())

    def test_body_flan(self):
        root, texts = self.draw(PsfEntry.objects.get(
            sheet__internal_id="SH-B101", product__can_height=101))
        self.assertEqual(self.pieces(root), 36)
        for text in ("36 pièces par feuille", "Largeur 952", "Longueur 926", "Longueur 105,1", "Largeur 229,97",
                     "Largeur de soudure (bande réservée) : 2,5 mm · "
                     "Recouvrement de soudure : 0,45 mm"):
            self.assertIn(text, texts)
        # Two sheet dimensions and two of one piece; no trim, pitch or cut line.
        self.assertEqual({g.get("data-dim") for g in root.iter(f"{NS}g") if g.get("data-dim")},
                         {"SW", "SL", "Hw", "BBL"})
        self.assertNotIn("coupé en 2 après soudure", texts)
        for text in ("A", "Recouvrement 0,45 mm", "Bande réservée 2,5 mm"):  # magnified detail
            self.assertIn(text, texts)

    def test_double_flan_gives_the_value_per_can(self):
        root, texts = self.draw(PsfEntry.objects.filter(product__cans_per_blank=2).first())
        self.assertEqual(self.pieces(root), 52)
        for text in ("104 pièces par feuille", "Longueur 32,6", "coupé en 2 après soudure"):
            self.assertIn(text, texts)

    def test_discs_on_a_rectangular_sheet(self):
        scroll = PsfEntry.objects.filter(sheet__profile="scroll").first()
        entry = self.save(entries.Dimensioning(
            material=scroll.sheet.raw_material, part=scroll.product.cut_reference.part_kind,
            diameter=scroll.product.diameter, can_height=scroll.product.can_height,
            blank_diameter=scroll.product.blank_diameter, sheet_length=scroll.sheet.mean_width + 50,  # not saved yet
            profile="rect"))
        root, texts = self.draw(entry)
        self.assertEqual({g.get("data-dim") for g in root.iter(f"{NS}g") if g.get("data-dim")},
                         {"L", "W", "D"})

    def test_every_loaded_entry_draws(self):
        for entry in PsfEntry.objects.all():
            with self.subTest(entry=str(entry)):
                root, texts = self.draw(entry)
                plan = entry.orders.get().revision.snapshot["plan"]["geometry"]
                self.assertEqual(self.pieces(root), plan["count"])
                if plan["geometry"] == "disc":
                    self.assertTrue(any(t.startswith("Diamètre") for t in texts))
                    self.assertFalse(any("soudure" in t for t in texts))
                    self.assertNotIn("A", texts)

    def figures(self, snapshot):
        with translation.override("fr"):
            return {r["key"]: r["value"] for r in simple_figures(snapshot)}

    def test_figures_of_a_body_flan(self):  # TC-76
        snapshot = self.snapshot(self.body())
        values = self.figures(snapshot)
        self.assertEqual(list(values), [
            "count", "net", "soudure", "overlap", "waste", "waste_mass"])
        self.assertEqual(list(values.values()),
                         ["36", "96,55", "2,15", "0,19", "1,30", "0,014"])
        self.assertEqual(snapshot["plan"]["result"]["utilization_pct"], "98.70")

    def test_figures_of_discs_have_no_soudure(self):
        values = self.figures(self.snapshot(
            PsfEntry.objects.filter(sheet__profile="scroll").first()))
        self.assertEqual(list(values), ["count", "net", "waste", "waste_mass"])

    def tips(self, root):
        return [e.find(f"{NS}title").text for e in root.iter() if e.get("class") == "piece"]

    def test_each_piece_names_its_number_and_size(self):
        root, texts = self.draw(self.body())
        tips = self.tips(root)
        self.assertEqual(len(tips), 36)
        self.assertEqual(tips[0], "Pièce 1 : Longueur 105,1 mm, Largeur 229,97 mm")
        for name in ("Matière nette", "Soudure", "Chute"):  # legend
            self.assertIn(name, texts)

    def test_a_double_flan_is_two_pieces(self):
        root, _texts = self.draw(PsfEntry.objects.filter(product__cans_per_blank=2).first())
        tips = self.tips(root)
        self.assertEqual(len(tips), 104)
        self.assertIn("Longueur 32,6 mm", tips[-1])

    def test_discs_have_two_legend_keys(self):
        root, texts = self.draw(PsfEntry.objects.filter(sheet__profile="scroll").first())
        self.assertTrue(self.tips(root)[0].startswith("Pièce 1 : Diamètre "))
        self.assertIn("Chute", texts)
        self.assertNotIn("Soudure", texts)

    def test_image_download(self):
        job = entries.place_order(self.users["planner"], self.body(), quantity=1000, unit="blanks")
        self.client.force_login(self.users["viewer"])
        response = self.client.get(reverse("cutting:simple_image", args=[job.pk, 1]))
        self.assertEqual(response["Content-Type"], "image/svg+xml")
        self.assertIn(f'filename="{job.number}-r1-simplifie.svg"', response["Content-Disposition"])
        ElementTree.fromstring(response.content)
        self.assertEqual(AuditLog.objects.filter(action="export_image").count(), 1)
