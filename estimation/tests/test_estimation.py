"""TC-50 to TC-54 with the FS §17.1 inputs."""
from datetime import date
from decimal import Decimal as D

from django.contrib.auth.models import User
from django.test import TestCase

from core.errors import ServiceError
from estimation.models import ConsumptionRate, Machine, MachineProfile, UnitPrice
from estimation.services import priced_total, run_estimate
from refdata.models import (CanFormat, CutReference, CatalogueVersion, CuttingProduct,
                            FormatPart, LayoutTemplate, RawMaterial, Sheet, SourceDocument)

SINCE = date(2026, 10, 15)
ACTIVE = {"status": "active"}


class EstimationTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = User.objects.create_user("planner")
        cls.user.profile.role = "planner"
        cls.user.profile.save()
        version = CatalogueVersion.objects.create(number=1)
        body_cut = CutReference.objects.create(version=version, ref_type="1", cut="03",
                                               label_fr="Corps 73")
        end_cut = CutReference.objects.create(version=version, ref_type="2", cut="33",
                                              label_fr="END 73")
        drd_cut = CutReference.objects.create(version=version, ref_type="2", cut="21",
                                              label_fr="DRD 65")
        drawing = SourceDocument.objects.create(number="1", title="Plan", **ACTIVE)
        body = CuttingProduct.objects.create(
            code="FP-73-101", geometry="rectangle", role="body", cut_reference=body_cut,
            welding_height=D("105.1"), blank_length=D("229.97"), inside_diameter=D("72.9"),
            default_reject_allowance=D("0.0125"), **ACTIVE)
        end = CuttingProduct.objects.create(
            code="DP-END-73", geometry="disc", role="bottom", cut_reference=end_cut,
            diameter=73, blank_diameter=D("88.7"), default_reject_allowance=D("0.01"), **ACTIVE)
        drd = CuttingProduct.objects.create(
            code="DP-DRD-65", geometry="disc", role="body", cut_reference=drd_cut,
            diameter=65, blank_diameter=D("116"), **ACTIVE)
        body_sheet = Sheet.objects.create(
            internal_id="SH-B101", nature="1", thickness=D("0.16"), profile="rect",
            width=952, length=926, **ACTIVE)
        end_sheet = Sheet.objects.create(
            internal_id="SH-E73", nature="1", thickness=D("0.19"), profile="scroll",
            height=870, mean_width=899, scroll_depth=D("44.85"), **ACTIVE)
        drd_sheet = Sheet.objects.create(
            internal_id="SH-D65", nature="1", thickness=D("0.17"), profile="scroll",
            height=832, mean_width=D("705.6"), scroll_depth=D("58.6"), **ACTIVE)
        proof = dict(drawing=drawing, validation="drawing", **ACTIVE)
        LayoutTemplate.objects.create(product=body, sheet=body_sheet, strategy="FLAN_GUILLOTINE",
                                      t1=D("2.5"), t2=3, expected_count=36, **proof)
        LayoutTemplate.objects.create(
            product=end, sheet=end_sheet, strategy="STAGGERED_SCROLL", web=1,
            margin_side=D("1.5"), margin_top=D("1.5"), min_edge_clearance=1,
            expected_count=110, **proof)
        LayoutTemplate.objects.create(
            product=drd, sheet=drd_sheet, strategy="STAGGERED_SCROLL", web=D("1.2"),
            margin_side=D("1.8"), margin_top=2, min_edge_clearance=D("1.2"),
            expected_count=48, **proof)

        cls.can = CanFormat.objects.create(name="73/70 × 101", type="3P", line_speed=600,
                                           **ACTIVE)
        FormatPart.objects.create(can_format=cls.can, role="body", product=body,
                                  source="stamped")
        FormatPart.objects.create(can_format=cls.can, role="bottom", product=end,
                                  source="stamped")
        FormatPart.objects.create(can_format=cls.can, role="top", source="bought", diameter=70)
        cls.drd = CanFormat.objects.create(name="DRD 65", type="2P", **ACTIVE)
        FormatPart.objects.create(can_format=cls.drd, role="body", product=drd, source="stamped")
        FormatPart.objects.create(can_format=cls.drd, role="top", source="bought", diameter=65)

        def rate(material, basis, value, **kw):
            ConsumptionRate.objects.create(material=material, basis=basis, value=D(value),
                                           source="budget", effective_from=SINCE, **kw, **ACTIVE)

        for material, value in (("varnish_internal", 26), ("white_external", 22),
                                ("varnish_overprint", 13)):
            rate(material, "g_m2", value, part_kind="body")
        rate("varnish_internal", "g_m2", 25, part_kind="end")
        rate("varnish_overprint", "g_m2", 15, part_kind="end")
        rate("varnish_internal", "g_m2", 25, part_kind="drd")
        rate("compound", "g_cover", "0.058", part_kind="end", diameter=73)
        for material, basis, value in (
                ("copper_wire", "g_can", "1.353"), ("seam_powder", "g_can", "0.106"),
                ("seam_varnish", "g_can", "0.027"), ("thinner", "l_kg", "0.25"),
                ("pallet", "per_million", 290), ("frame", "per_million", 290),
                ("layer_pad", "per_million", 3770), ("stretch_film", "per_million", "109.3"),
                ("strapping", "per_million", 3248)):
            rate(material, basis, value, can_format=cls.can)

        for material, unit, amount, diameter in (
                ("tinplate", "t", 182250, None), ("copper_wire", "kg", 1768, None),
                ("seam_powder", "kg", 1321, None), ("seam_varnish", "kg", 944, None),
                ("thinner", "l", 415, None), ("pallet", "pc", 1050, None),
                ("frame", "pc", 300, None), ("layer_pad", "pc", 57, None),
                ("stretch_film", "kg", 230, None), ("strapping", "roll", 3500, None),
                ("cover_eoe", "pc", "4.55", 70), ("cover_eoe", "pc", "4.50", 65)):
            UnitPrice.objects.create(material=material, unit=unit, amount=D(str(amount)),
                                     diameter=diameter, source="PPI", effective_from=SINCE,
                                     **ACTIVE)

        for name, kind, limits, speeds in (
                ("Hengli", "shear", {"width": [500, 1200], "length": [500, 1200]},
                 {"cuts_per_min": 70, "m_per_min": 56}),
                ("SGS.120", "slitter", {"width": [650, 1150], "length": [450, 1100],
                                        "blank_height": [45, 550], "strips": [2, 20]},
                 {"sheets_per_min": 30, "strokes_per_min": 150}),
                ("Ligne 73", "line", {"formats": ["73/70 × 101"]}, {"cans_per_min": 600})):
            machine = Machine.objects.create(name=name, kind=kind, operation=name,
                                             limits=limits, **ACTIVE)
            MachineProfile.objects.create(machine=machine, name="catalogue", speeds=speeds,
                                          source="FS", origin="catalogue", is_default=True,
                                          **ACTIVE)

    def estimate(self, can_format=None, cans=8_000_000, **row):
        demand = [{"month": date(2027, 1, 1), "can_format": can_format or self.can,
                   "cans": cans, **row}]
        return run_estimate(self.user, name="Budget", demand=demand)

    def test_tc50_worked_example(self):
        estimate = self.estimate()
        lines = {(line.part, line.material): line for line in estimate.lines.all()}
        self.assertEqual(lines["body", "tinplate"].sheets, 225_000)
        self.assertEqual(lines["bottom", "tinplate"].sheets, 73_455)
        self.assertEqual(lines["", "copper_wire"].quantity, 10_824)
        self.assertEqual(lines["", "thinner"].quantity, 54)
        self.assertIsNone(lines["", "strapping"].cost)
        self.assertLessEqual(abs(priced_total(estimate) - 123_319_674), 2)
        self.assertTrue(estimate.is_partial)

    def test_coil_margin_scrap_is_bought_with_the_sheets(self):  # TC-85, FS §17
        def body_line():
            return self.estimate().lines.get(part="body", material="tinplate")

        plain = body_line()
        self.assertIsNone(plain.margin_scrap)
        coil = RawMaterial.objects.create(supply_form="coil", nature="1", thickness=D("0.16"),
                                          width=D(962), **ACTIVE)
        Sheet.objects.filter(internal_id="SH-B101").update(
            raw_material=coil, margin_mode="both", margin_left=5, margin_right=5)
        line = body_line()
        self.assertEqual(line.margin_scrap, D("2.616876"))  # 225,000 × 0.011631 kg
        self.assertEqual(line.quantity, plain.quantity + line.margin_scrap)
        self.assertGreater(line.cost, plain.cost)

    def test_tc51_hours(self):
        estimate = self.estimate()
        hours = {(r["kind"], r["part"]): r["hours"] for r in estimate.resources}
        self.assertEqual(hours, {("shear", "body"): "62.0", ("slitter", "body"): "125.0",
                                 ("shear", "bottom"): "19.7", ("line", ""): "277.8"})
        line = next(r for r in estimate.resources if r["kind"] == "line")
        self.assertEqual(line["load"], "0.902")

    def test_tc52_drd(self):
        estimate = self.estimate(self.drd, 1_000_000)
        parts = set(estimate.lines.values_list("part", "material"))
        self.assertIn(("top", "cover_eoe"), parts)
        self.assertEqual({p for p, _ in parts}, {"body", "top"})
        self.assertFalse({"copper_wire", "seam_powder", "compound"} & {m for _, m in parts})

    def test_tc53_no_drawing_template(self):
        with self.assertRaises(ServiceError) as caught:
            self.estimate(sources={"top": "stamped"})
        self.assertEqual(caught.exception.code, "E-TEMPLATE")

    def test_tc54_old_totals_unchanged(self):
        old = self.estimate()
        total = priced_total(old)
        UnitPrice.objects.create(material="tinplate", unit="t", amount=200_000, source="new",
                                 effective_from=date(2026, 12, 1), **ACTIVE)
        self.assertEqual(priced_total(old), total)
        self.assertGreater(priced_total(self.estimate()), total)

    def test_price_date_rule(self):  # A-6
        UnitPrice.objects.create(material="copper_wire", unit="kg", amount=2000, source="new",
                                 effective_from=date(2027, 1, 2), **ACTIVE)
        line = self.estimate().lines.get(material="copper_wire")
        self.assertEqual(line.unit_price.effective_from, SINCE)  # not yet in force on 1 Jan
        early = run_estimate(self.user, name="Early", demand=[
            {"month": date(2026, 9, 1), "can_format": self.can, "cans": 1000}])
        line = early.lines.get(material="cover_eoe")  # needs a price only, no rate
        self.assertEqual(line.unit_price.effective_from, SINCE)  # earliest later one
        self.assertIn("later_price", {k for w in early.warnings for k in w})

    def test_role_and_duplicates(self):
        viewer = User.objects.create_user("viewer")
        row = {"month": date(2027, 1, 1), "can_format": self.can, "cans": 10}
        for user, demand, code in ((viewer, [row], "E-ROLE"), (self.user, [row, row], "E-INPUT")):
            with self.assertRaises(ServiceError) as caught:
                run_estimate(user, name="x", demand=demand)
            self.assertEqual(caught.exception.code, code)
