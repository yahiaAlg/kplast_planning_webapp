"""A blank smaller than the sheet's scroll pitch still clears the scroll edge."""
from decimal import Decimal as D
from unittest import TestCase

from engine.disc import StaggeredScroll
from engine.types import ProductSpec, SheetSpec, TemplateParams


class ScrollOffsetTests(TestCase):
    def layout(self, blank: str):
        sheet = SheetSpec(profile="scroll", thickness=D("0.2"), height=D(828), mean_width=D(935), scroll_depth=D(58))
        product = ProductSpec(geometry="disc", blank_diameter=D(blank))
        params = TemplateParams(web=D("1.1"), margin_side=D("1.5"), margin_top=D("1.5"),
                                min_edge_clearance=D("1.1"))
        return StaggeredScroll().layout(sheet, product, params)

    def test_smaller_blank_keeps_the_side_margin(self) -> None:
        for blank in ("115.5", "114", "112"):
            with self.subTest(blank):
                result = self.layout(blank)
                self.assertEqual(result.count, 64)
                px = D(blank) + D("1.1")
                even_left = min(c.x for c in result.discs if c.i == 0) - D(blank) / 2
                odd_left = min(c.x for c in result.discs if c.i == 1) - D(blank) / 2
                self.assertGreaterEqual(even_left - D(58), D("1.1"))  # type: ignore[operator]
                self.assertEqual(even_left - odd_left, px / 2)
