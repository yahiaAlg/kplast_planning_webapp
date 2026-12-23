import json
import unittest
from dataclasses import replace
from decimal import ROUND_HALF_UP
from decimal import Decimal as D

from engine.balance import area_balance
from engine.registry import STRATEGIES
from engine.types import ProductSpec, SheetSpec, TemplateParams
from engine.validation import validate

# SW, SL, t, Hw, BBL, Ds, T1, T2, cans per blank, count, cutters
FLANS = {
    "FP-52-73": ("926", "1000", ".15", "76.7", "165.54", "52.4", "2.5", "3", 1, 72, 20),
    "FP-65-29": ("854", "827", ".15", "65.2", "205.44", "65.1", "3", "2.5", 2, 52, 19),
    "FP-73-101": ("952", "926", ".16", "105.1", "229.97", "72.9", "2.5", "3", 1, 36, 15),
    "FP-73-106": ("996", "926", ".16", "110.1", "229.97", "72.9", "2.5", "3", 1, 36, 15),
    "FP-99-110": ("919", "942", ".17", "114.2", "312", "99", "2.5", "3", 1, 24, 13),
}
# H, Ws, D, web, ms, mt, clearance, depth, scroll / staggered rect / straight counts
DISCS = {
    "END-52": ("900", "955.4", "67.1", "1", "1.5", "1.5", "1", "34.05", 210, 203, 182),
    "END-65": ("935", "981.2", "80.6", "1", "1.5", "1.5", "1", "40.8", 156, 150, 132),
    "END-73": ("870", "899", "88.7", "1", "1.5", "1.5", "1", "44.85", 110, 105, 90),
    "END-99": ("828", "935", "115.5", "1.1", "1.5", "1.5", "1.1", "58", 64, 60, 56),
    "DRD-65": ("832", "705.6", "116", "1.2", "1.8", "2", "1.2", "58.6", 48, 44, 42),
    "DRD-83": ("940", "909.6", "150", "1.2", "1.8", "1.5", "1.2", "75.6", 42, 39, 36),
    "EOE-65": ("804.801", "997", "82", "1", "1", "2", ".75", "41.5", 132, 127, 108),
    "EOE-70": ("855.517", "1060", "87.25", "1", "1", "2", ".75", "44.125", 132, 127, 108),
}


def flan_case(name):
    sw, sl, t, hw, bbl, ds, t1, t2, cans, count, cutters = FLANS[name]
    sheet = SheetSpec("rect", D(t), width=D(sw), length=D(sl))
    product = ProductSpec("rectangle", welding_height=D(hw), blank_length=D(bbl),
                          inside_diameter=D(ds), cans_per_blank=cans)
    params = TemplateParams(t1=D(t1), t2=D(t2), expected_count=count, drawing_validated=True)
    return sheet, product, params, count, cutters


def disc_case(name):
    h, ws, dia, web, ms, mt, clear, depth, *counts = DISCS[name]
    sheet = SheetSpec("scroll", D(".19"), height=D(h), mean_width=D(ws))
    product = ProductSpec("disc", blank_diameter=D(dia))
    params = TemplateParams(web=D(web), margin_side=D(ms), margin_top=D(mt),
                            min_edge_clearance=D(clear), scroll_depth=D(depth),
                            expected_count=counts[0], drawing_validated=True)
    return sheet, product, params, counts


def run(code, sheet, product, params):
    result = STRATEGIES[code].layout(sheet, product, params)
    return result, {i.code for i in validate(result, sheet, product, params)}


class LayoutTests(unittest.TestCase):
    def test_flans(self):
        for name in FLANS:
            with self.subTest(name):
                sheet, product, params, count, cutters = flan_case(name)
                result, issues = run("FLAN_GUILLOTINE", sheet, product, params)
                self.assertEqual((result.count, result.info["cutters"], issues),
                                 (count, cutters, set()))

    def test_flan_residuals_and_cans(self):  # TC-01, TC-02
        sheet, product, params, *_ = flan_case("FP-52-73")
        info = run("FLAN_GUILLOTINE", sheet, product, params)[0].info
        self.assertEqual((info["n"], info["m"], info["width_residual"], info["length_residual"]),
                         (12, 6, D("5.6"), D("6.76")))
        sheet, product, params, *_ = flan_case("FP-65-29")
        result = run("FLAN_GUILLOTINE", sheet, product, params)[0]
        self.assertEqual(result.count * product.cans_per_blank, 104)

    def test_flan_balance(self):  # TC-11
        for name in FLANS:
            with self.subTest(name):
                sheet, product, params, *_ = flan_case(name)
                result = run("FLAN_GUILLOTINE", sheet, product, params)[0]
                areas, _ = area_balance(result, sheet, product)
                self.assertEqual(areas["product"] + areas["trim"], areas["sheet"])
                self.assertTrue(0 < areas["welding_reserved"] < areas["product"])

    def test_discs_all_strategies(self):
        codes = ("STAGGERED_SCROLL", "STAGGERED_RECT", "STRAIGHT_GRID")
        for name in DISCS:
            sheet, product, params, counts = disc_case(name)
            for code, expected in zip(codes, counts):
                with self.subTest(name=name, strategy=code):
                    checked = replace(params, drawing_validated=code == codes[0])
                    result, issues = run(code, sheet, product, checked)
                    self.assertEqual((result.count, issues), (expected, set()))

    def test_drd65_outline(self):  # TC-07
        sheet, product, params, _ = disc_case("DRD-65")
        result, _ = run("STAGGERED_SCROLL", sheet, product, params)
        values = [result.info[k].quantize(D("0.01"), rounding=ROUND_HALF_UP)
                  for k in ("flat", "first_edge", "last_edge")]
        self.assertEqual(values, [D("67.67"), D("93.83"), D("95.35")])
        self.assertEqual(result.to_dict()["bbox"][0], "764.200")

    def test_rotated_grain(self):  # TC-12
        sheet, product, params, *_ = flan_case("FP-52-73")
        _, issues = run("FLAN_GUILLOTINE", replace(sheet, rolling_direction="width"),
                        product, params)
        self.assertIn("E-GRAIN", issues)

    def test_extra_column(self):  # TC-13
        sheet, product, params, _ = disc_case("END-65")
        _, issues = run("STAGGERED_SCROLL", sheet, product, replace(params, columns=13))
        self.assertTrue({"E-GEOM-OUT", "E-COUNT"} <= issues)

    def test_deterministic(self):  # TC-14
        sheet, product, params, _ = disc_case("END-52")
        first, second = (json.dumps(run("STAGGERED_SCROLL", sheet, product, params)[0].to_dict())
                         for _ in range(2))
        self.assertEqual(first, second)


if __name__ == "__main__":
    unittest.main()
