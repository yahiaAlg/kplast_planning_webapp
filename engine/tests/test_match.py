import unittest
from dataclasses import replace
from decimal import Decimal as D

from engine import match
from engine.balance import check_soudure, count_check, soudure_shares
from engine.codify import cut_use, dimension_key, place, propose
from engine.defaults import RESERVE_BAND, WELD_OVERLAP, default_layout
from engine.match import DimensionSet, check, hints, notices
from engine.material import coil_usage, designation, sheet_width
from engine.plan import calculate
from engine.types import EngineError, ProductSpec, SheetSpec


def body(height, hw, bbl, width="952", thickness="0.16"):
    return DimensionSet("1", D(thickness), D(width), D("926"), "body", D(73), D(height),
                        D(hw), D(bbl), 1)


def disc(diameter, blank, nature="1", part="end", thickness="0.19", width="900",
         length="955.4"):
    return DimensionSet(nature, D(thickness), D(width), D(length), part, D(diameter), None,
                        blank_diameter=D(blank))


H101, H106 = body("101", "105.1", "229.97"), body("106", "110.1", "229.97", width="996")
END52 = disc(52, "67.1")
ENTRIES = [("h101", H101), ("h106", H106), ("end52", END52)]

# FS §5.2 and §5.4: the codes 01-12 with their sheet sizes, and the cuts of catalogue v1.
SIZES = [("01", ".15", "854", "827"), ("02", ".15", "926", "1000"), ("03", ".17", "832", "705.6"),
         ("04", ".16", "952", "926"), ("05", ".16", "996", "926"), ("06", ".17", "919", "942"),
         ("07", ".17", "940", "909.6"), ("08", ".19", "870", "899"), ("10", ".19", "900", "955.4"),
         ("11", ".20", "935", "981.2"), ("12", ".20", "828", "935")]
CODES = [(c, dimension_key(D(t), D(a), D(b))) for c, t, a, b in SIZES]
CUTS = {cut: cut_use(cut, label) for cut, label in (
    ("01", "3 pièces Ø52 mm"), ("02", "3 pièces Ø65 mm"), ("03", "3 pièces Ø73 mm"),
    ("04", "3 pièces Ø99 mm"), ("20", "DRD Ø65 mm"), ("21", "DRD Ø83 mm"), ("30", "END 52 mm"),
    ("31", "END 65 mm"), ("32", "END 73 mm"), ("33", "END 99 mm"), ("40", "EOE 52 mm"))}
LISTED = ["D02110111", "D01110211", "D05110311", "D04110411", "D06110511", "D08112412",
          "D09112432"]


def proposed(typed, strategy="FLAN_GUILLOTINE", **extra):
    return propose(typed, strategy, **{"codes": CODES, "cuts": CUTS, "listed": LISTED, **extra})


def count(typed, **params):
    """Pieces per sheet with the default parameters."""
    strategy, defaults = default_layout(typed.part, typed.diameter, "rect")
    sheet = SheetSpec("rect", typed.thickness, width=typed.sheet_width,
                      length=typed.sheet_length)
    product = ProductSpec("rectangle", welding_height=typed.flan_height,
                          blank_length=typed.flan_length)
    return calculate(sheet, product, replace(defaults, **params), strategy).layout.count


class CheckTests(unittest.TestCase):
    def codes(self, result):
        return [h.code for h in result.hints]

    def test_match(self):  # TC-62
        result = check(H101, ENTRIES)
        self.assertEqual((result.kind, result.entry, result.differences, result.hints),
                         (match.MATCH, "h101", (), ()))
        self.assertEqual(count(H101), 36)

    def test_match_within_tolerance_lists_what_changed(self):
        result = check(replace(H101, sheet_width=D("953"), flan_height=D("105.15")), ENTRIES)
        self.assertEqual((result.kind, result.entry), (match.MATCH, "h101"))
        self.assertEqual([d.field for d in result.differences], ["sheet_width", "flan_height"])
        for typed in (replace(H101, sheet_width=D("953.01")),
                      replace(H101, flan_height=D("105.151")),
                      replace(H101, thickness=D("0.161"))):
            self.assertEqual(check(typed, ENTRIES).kind, match.CLOSE)

    def test_one_difference_is_close(self):  # TC-63
        result = check(replace(H101, flan_length=D("299.97")), ENTRIES)
        self.assertEqual((result.kind, result.entry), (match.CLOSE, "h101"))
        self.assertEqual([(d.field, d.typed, d.known) for d in result.differences],
                         [("flan_length", D("299.97"), D("229.97"))])
        self.assertEqual(self.codes(result), ["H-FLAN-LENGTH"])

    def test_swapped_values(self):  # TC-64
        result = check(replace(H101, flan_height=D("229.97"), flan_length=D("105.1")), ENTRIES)
        self.assertIn("H-SWAP", self.codes(result))
        # 65 x 29: two cans per blank, so the typed sides are Hw / u and BBL.
        double = DimensionSet("1", D(".15"), D(854), D(827), "body", D(65), D(29), D("65.2"),
                              D("205.44"), 2)
        typed = replace(double, flan_height=D("410.88"), flan_length=D("32.6"))
        self.assertIn("H-SWAP", [h.code for h in hints(typed, [("x", double)])])

    def test_same_sheet_and_part(self):  # TC-65
        typed = body("90", "94.1", "229.97")
        result = check(typed, ENTRIES)
        self.assertEqual((result.kind, result.entry), (match.SAME_PART, "h101"))
        self.assertEqual([d.field for d in result.differences], ["can_height", "flan_height"])
        self.assertEqual(count(typed), 40)
        proposal = proposed(typed)
        self.assertEqual((proposal.code, proposal.proposed_dimension, proposal.proposed_cut),
                         ("D04110311", False, False))
        self.assertEqual(proposal.designation, "Feuille Fer Blanc Nu Corps 3 pieces Ø73")

    def test_close_blank(self):  # TC-67
        typed = disc(52, "68")
        result = check(typed, ENTRIES)
        self.assertEqual((result.kind, result.entry, result.hints), (match.CLOSE, "end52", ()))
        self.assertEqual(result.differences[0].known, D("67.1"))
        sheet = SheetSpec("scroll", D(".19"), height=D(900), mean_width=D("955.4"))
        strategy, params = default_layout("end", D(52), "scroll")
        product = ProductSpec("disc", blank_diameter=D(68))
        self.assertEqual(calculate(sheet, product, params, strategy).layout.count, 182)

    def test_new(self):
        result = check(disc(52, "67.1", nature="2"), ENTRIES)
        self.assertEqual((result.kind, result.entry), (match.NEW, None))

    def test_hints(self):
        names = lambda typed, sheets=(): [h.code for h in hints(typed, sheets=sheets)]
        self.assertEqual(names(body("101", "107", "229.97")), ["H-FLAN-HEIGHT"])
        self.assertEqual(names(disc(52, "72")), ["H-BLANK"])
        self.assertEqual(names(disc(65, "116", part="drd")), [])
        known = [(D("955.4"), D("989.45"))]
        self.assertEqual(names(disc(52, "67.1", length="990"), known), ["H-BOUNDING-WIDTH"])
        self.assertEqual(names(disc(52, "67.1"), known), [])

    def test_notices(self):
        known = {"grade": "TH550", "reserve_band": D("2.5"), "overlap": D("0.45")}
        typed = {"grade": "TH415", "reserve_band": D("2.5"), "overlap": None}
        self.assertEqual([d.field for d in notices(typed, known)], ["grade"])


class CodificationTests(unittest.TestCase):
    def test_new_size_gets_code_15(self):  # TC-66
        proposal = proposed(body("101", "105.1", "229.97", width="960"))
        self.assertEqual((proposal.code, proposal.proposed_dimension), ("D15110311", True))

    def test_reserved_places_and_cuts(self):
        typed = body("101", "105.1", "229.97", width="960")
        held = [("15", dimension_key(D(".16"), D(960), D(926)))]
        self.assertEqual(proposed(typed, reserved_codes=held).dimension, "15")
        wider = replace(typed, sheet_width=D(970), diameter=D(83))
        proposal = proposed(wider, reserved_codes=held, reserved_cuts={"05": ("body", D(83))})
        self.assertEqual((proposal.dimension, proposal.cut, proposal.proposed_cut),
                         ("20", "05", True))

    def test_next_free_cut_never_completes_a_listed_code(self):
        self.assertEqual(proposed(replace(H101, diameter=D(83))).cut, "05")
        # On sheet 06, cut 05 would give the listed D06110511.
        typed = DimensionSet("1", D(".17"), D(919), D(942), "body", D(83), D(110), D("114.2"),
                             D("261"), 1)
        self.assertEqual(proposed(typed).code, "D06110611")
        self.assertEqual(proposed(disc(70, "87.25"), "STAGGERED_SCROLL").code, "D10123412")
        self.assertEqual(proposed(replace(H101, diameter=D(70))).cut, "03")

    def test_full_cut_range_leaves_no_code(self):
        full = {f"{n:02d}": ("body", D(n)) for n in range(1, 11)}
        proposal = proposed(replace(H101, diameter=D(83)), cuts=full)
        self.assertEqual((proposal.code, proposal.cut), ("", None))

    def test_places(self):
        key = lambda n: dimension_key(D(".16"), D(n), D(900))
        taken = lambda *codes: {c: key(1000 + 10 * c) for c in codes}
        self.assertEqual(place(key(1), {}), (15, []))
        self.assertEqual(place(key(2000), taken(15, 20)), (25, []))
        self.assertEqual(place(key(1175), taken(15, 20)), (17, []))     # TC-77
        self.assertEqual(place(key(1), taken(15)), (13, []))
        self.assertEqual(place(key(1), taken(20)), (16, []))
        self.assertEqual(place(key(2500), taken(96)), (98, []))
        self.assertEqual(place(key(1155), taken(15, 16, 17)),           # TC-78, TC-79
                         (16, [(16, 17), (17, 18)]))
        self.assertEqual(place(key(1155), taken(15, 16, 17, 20)),
                         (16, [(16, 17), (17, 18)]))
        self.assertEqual(place(key(1), taken(13, 14)), (13, [(13, 14), (14, 15)]))
        self.assertEqual(place(key(2500), taken(98, 99)), (99, [(98, 97), (99, 98)]))
        self.assertEqual(place(key(1985), taken(98, 99)), (98, [(98, 97)]))
        self.assertEqual(place(key(1505), taken(*range(13, 100))), (None, []))
        self.assertEqual(place(key(1), {**taken(*range(13, 100)), 4: key(1)}), (None, []))

    def test_shift_is_reported_as_codes(self):  # TC-78
        held = [(f"{c}", dimension_key(D(".16"), D(w), D(926)))
                for c, w in ((15, 955), (16, 965), (17, 975))]
        proposal = proposed(replace(H101, sheet_width=D(960)), codes=CODES + held)
        self.assertEqual((proposal.code, proposal.moves),
                         ("D16110311", (("16", "17"), ("17", "18"))))


class NearestTests(unittest.TestCase):
    def test_cans_per_blank_can_differ(self):  # once a TypeError: int and Decimal gaps
        result = check(replace(H101, cans_per_blank=2), ENTRIES)
        self.assertEqual((result.kind, result.entry), ("close", "h101"))

    def test_closest_entry_of_a_new_result(self):  # FS §10.2
        typed = replace(H101, can_height=D(90), flan_height=D("94.1"), sheet_length=D(1100))
        self.assertEqual(check(typed, ENTRIES).kind, "new")
        self.assertEqual(match.closest(typed, ENTRIES), "h101")
        self.assertIsNone(match.closest(replace(typed, nature="2"), ENTRIES))
        self.assertEqual([x.field for x in match.differing(typed, H101)],
                         ["sheet_length", "can_height", "flan_height"])


class BundleAndSoudureTests(unittest.TestCase):
    def test_declared_count(self):  # TC-75
        self.assertEqual(count_check(32, count(H101)), "mismatch")
        self.assertEqual(count_check(36, 36), "confirmed")
        self.assertEqual(count_check(32, None), "unverified")
        self.assertEqual(count_check(None, 36), "computed")

    def test_layout_variant_reaches_declared_count(self):  # TC-82
        self.assertEqual(count_check(32, count(H101, t1=D("3.5"))), "confirmed")
        self.assertEqual(count(H101), 36)

    def test_soudure_shares(self):  # TC-76, TC-80
        sheet = SheetSpec("rect", D(".16"), width=D(952), length=D(926))
        strategy, params = default_layout("body", D(73), "rect")

        def shares(band, overlap):
            product = ProductSpec("rectangle", welding_height=D("105.1"),
                                  blank_length=D("229.97"), reserve_band=band)
            plan = calculate(sheet, product, params, strategy)
            return plan, soudure_shares(plan.layout, sheet, product, overlap)

        plan, values = shares(RESERVE_BAND, WELD_OVERLAP)
        self.assertEqual(values, {"net": D("96.55"), "soudure": D("2.15"),
                                  "overlap": D("0.19"), "waste": D("1.30")})
        self.assertEqual(plan.utilization_pct, D("98.70"))
        changed, _ = shares(D(3), D("0.6"))
        self.assertEqual((changed.layout.count, changed.utilization_pct), (36, D("98.70")))
        for band, overlap in ((D("2.5"), D("2.6")), (D("2.5"), D(-1)), (D(-1), None)):
            with self.assertRaises(EngineError):
                check_soudure(band, overlap)
        check_soudure(D("2.5"), D("2.5"))

    def test_coil_steel(self):  # TC-85
        width = sheet_width(D(962), "both", left=D(5))
        used = coil_usage(1, D(962), width, D(926), D(".16"))
        self.assertEqual([used[k].quantize(D(".001")) for k in ("coil_kg", "sheet_kg", "scrap_kg")],
                         [D("1.119"), D("1.107"), D("0.012")])

    def test_workbook_designations(self):  # TC-84, FS §6.4
        for nature, rows in (("1", ".15x926 .15x854 .16x996 .16x952 .17x919 .17x940 .17x832"),
                             ("2", ".20x828 .20x935 .19x900 .19x870 .18x805 .18x856")):
            for row in rows.split():
                thickness, width = row.split("x")
                steel = "Blanc" if nature == "1" else "ECCS"
                self.assertEqual(designation(nature, "coil", D(thickness), D(width)),
                                 f"Fer {steel} Nu B 0,{thickness[1:]}x{width}mm")


class SuggestTests(unittest.TestCase):  # update 3.5, S4
    @staticmethod
    def typed(**values):
        base = dict(nature="1", thickness=None, sheet_width=None, sheet_length=None,
                    part="body", diameter=None, can_height=None)
        return DimensionSet(**{**base, **{k: D(v) if isinstance(v, str) and k not in
                                          ("nature", "part") else v
                                          for k, v in values.items()}})

    def found(self, field, text, entries=ENTRIES, **values):
        return match.suggest(self.typed(**values), entries, field, text)

    def test_prefix_first_then_the_smallest_gap(self):
        entries = [("near", body("101", "105.1", "164")), ("long", body("101", "105.1", "165.54"))]
        self.assertEqual(self.found("flan_length", "165", entries, flan_length="165"),
                         ["long", "near"])
        self.assertEqual(self.found("flan_height", "105,1", flan_height="105.1")[0], "h101")

    def test_same_part_and_sheet_come_first(self):
        self.assertEqual(self.found("flan_length", "229", flan_length="229",
                                    sheet_width="996"), ["h106", "h101"])
        entries = [("disc", disc(73, "88.6")), ("body", H101)]
        self.assertEqual(self.found("diameter", "73", entries, diameter="73"), ["body", "disc"])

    def test_other_steel_far_values_and_empty_text_give_nothing(self):
        self.assertEqual(self.found("flan_length", "229", nature="2", flan_length="229"), [])
        self.assertEqual(self.found("flan_length", "400", flan_length="400"), [])
        self.assertEqual(self.found("flan_length", " "), [])
        self.assertEqual(self.found("can_height", "73", [("end52", END52)]), [])

    def test_at_most_five(self):
        entries = [(n, body(str(100 + n), "105.1", "229.97")) for n in range(8)]
        self.assertEqual(self.found("can_height", "10", entries), [0, 1, 2, 3, 4])

    def test_every_match_is_counted(self):
        self.assertEqual(match.matching(H101, ENTRIES + [("twin", H101)]), ["h101", "twin"])


if __name__ == "__main__":
    unittest.main()


class SizeSearchTests(unittest.TestCase):
    SIZES = [(1, D(".15"), D(926)), (2, D(".15"), D(854)), (3, D(".16"), D(926)),
             (4, D(".16"), D("926.5")), (5, D(".20"), D(935))]

    def test_thickness_is_exact_and_width_within_one_mm(self):
        self.assertEqual(match.size_matches(D("0.150"), D(925), self.SIZES), [1])
        self.assertEqual(match.size_matches(D(".15"), D("927.1"), self.SIZES), [])
        self.assertEqual(match.size_matches(D(".151"), D(926), self.SIZES), [])

    def test_exact_width_leaves_the_near_ones_out(self):
        self.assertEqual(match.size_matches(D(".16"), D(926), self.SIZES), [3])
        self.assertEqual(match.size_matches(D(".16"), D("926.2"), self.SIZES), [3, 4])

    def test_a_value_not_typed_does_not_filter(self):
        self.assertEqual(match.size_matches(D(".15"), None, self.SIZES), [1, 2])
        self.assertEqual(match.size_matches(None, D(935), self.SIZES), [5])
        self.assertEqual(len(match.size_matches(None, None, self.SIZES)), 5)

    def test_closest_sizes(self):
        sizes = [(t, w) for _key, t, w in self.SIZES] * 2  # repeats are one size
        self.assertEqual(match.closest_sizes(D(".15"), D(930), sizes),
                         [(D(".15"), D(926)), (D(".16"), D("926.5")), (D(".16"), D(926))])
        self.assertEqual(match.closest_sizes(None, D(850), sizes, 1), [(D(".15"), D(854))])
        self.assertEqual(match.closest_sizes(None, None, sizes), [])
