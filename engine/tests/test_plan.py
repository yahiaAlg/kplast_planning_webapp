import json
import unittest
from dataclasses import replace
from decimal import Decimal as D

from engine import psf
from engine.plan import calculate, compare
from engine.types import EngineError
from engine.tests.test_layouts import DISCS, FLANS, disc_case, flan_case

UTILIZATION = dict(zip(list(FLANS) + list(DISCS), (
    "98.72 98.62 98.70 98.83 98.78 "
    "86.36 86.76 86.91 86.61 86.41 86.80 86.88 87.03").split()))

CUTS = {c: (t, c) for t, cs in (("1", "01 02 03 04"),
                                ("2", "20 21 30 31 32 33 40 41 42 43 44 45")) for c in cs.split()}
CATALOGUE = psf.Catalogue({f"{n:02d}": f"dim {n}" for n in range(1, 13)}, CUTS)


class PlanTests(unittest.TestCase):
    def test_utilization_and_balance(self):  # TC-03, TC-04, TC-11
        for name, expected in UTILIZATION.items():
            with self.subTest(name):
                flan = name in FLANS
                sheet, product, params = (flan_case if flan else disc_case)(name)[:3]
                strategy = "FLAN_GUILLOTINE" if flan else "STAGGERED_SCROLL"
                plan = calculate(sheet, product, params, strategy)
                self.assertEqual(str(plan.utilization_pct), expected)

    def test_quantities(self):  # TC-08, TC-09, TC-10
        cases = (
            (disc_case, "END-65", ".20", ".0075", "blanks", (6459, 7604, "9303.237")),
            (flan_case, "FP-65-29", ".15", ".0125", "cans", (9736, 12544, "8096.641")),
            (flan_case, "FP-73-101", ".16", ".0125", "blanks", (28125, 12500, "31140.824")))
        for case, name, t, reject, unit, expected in cases:
            with self.subTest(name):
                sheet, product, params = case(name)[:3]
                strategy = "FLAN_GUILLOTINE" if case is flan_case else "STAGGERED_SCROLL"
                data = calculate(replace(sheet, thickness=D(t)), product, params, strategy,
                                 1_000_000, D(reject), unit).to_dict()["result"]
                self.assertEqual((data["sheets"], data["surplus"], data["mass_kg"]), expected)
                json.dumps(data)

    def test_api_areas_close(self):  # requirements §12 example
        areas = calculate(*disc_case("END-65")[:3], "STAGGERED_SCROLL").to_dict()["area_mm2"]
        self.assertEqual(areas, {"sheet": "917422.000", "product": "795947.757",
                                 "skeleton": "103623.452", "edge_trim": "17850.791"})

    def test_compare(self):  # TC-34
        sheet, product, params = disc_case("END-52")[:3]
        report = compare(sheet, product, params, template_strategy="STAGGERED_SCROLL")
        self.assertEqual([e["pieces_per_sheet"] for e in report["entries"]], [210, 203, 182])
        self.assertEqual(report["best_among_evaluated"], "STAGGERED_SCROLL")


class PsfTests(unittest.TestCase):
    def test_product_codes(self):  # FS §5.5, TC-20
        table = """02 1 01 1 D02110111|01 1 02 1 D01110211|04 1 03 1 D04110311|
            05 1 03 1 D05110311|06 1 04 1 D06110411|10 2 30 2 D10123012|11 2 31 2 D11123112|
            08 2 32 2 D08123212|12 2 33 2 D12123312|03 2 20 2 D03122012|07 2 21 2 D07122112"""
        for row in table.split("|"):
            dimension, ref_type, cut, execution, expected = row.split()
            parsed, _ = psf.generate(CATALOGUE, dimension=dimension, nature="1",
                                     ref_type=ref_type, cut=cut, execution=execution)
            self.assertEqual(parsed.code, expected)

    def test_rejections(self):  # TC-20, TC-21
        product = psf.ProductCode("1", "03")
        self.assertFalse(psf.parse("D04110411", CATALOGUE, product=product).valid)
        self.assertFalse(psf.parse("D06110511", CATALOGUE).valid)
        with self.assertRaises(EngineError):
            psf.generate(CATALOGUE, dimension="04", nature="1", ref_type="2", cut="03",
                         execution="2")

    def test_no_dimension_code(self):  # TC-22
        parsed, warnings = psf.for_plan(CATALOGUE, psf.SheetCode(None, "1"),
                                        psf.ProductCode("2", "41"), "STAGGERED_SCROLL")
        self.assertIsNone(parsed)
        self.assertEqual(warnings[0]["code"], "W-NOCODE")


if __name__ == "__main__":
    unittest.main()
