import unittest
from decimal import Decimal as D

from engine.material import designation, sheet_width
from engine.types import EngineError


class DesignationTests(unittest.TestCase):
    def test_coil_and_bundle(self):
        self.assertEqual(designation("1", "coil", D("0.15"), D("926.000")),
                         "Fer Blanc Nu B 0,15x926mm")
        self.assertEqual(designation("2", "coil", D("0.2"), D("804.5")),
                         "Fer ECCS Nu B 0,20x804,5mm")
        self.assertEqual(designation("1", "bundle", D("0.175"), D("926"), D("1000")),
                         "Fer Blanc Nu F 0,175x926x1000mm")


class MarginTests(unittest.TestCase):
    def test_modes(self):  # TC-86
        self.assertEqual(sheet_width(D("962")), D("962"))
        self.assertEqual(sheet_width(D("962"), "percent", percent=D("1")), D("952.380"))
        self.assertEqual(sheet_width(D("962"), "both", left=D("5")), D("952"))
        self.assertEqual(sheet_width(D("962"), "each", left=D("4"), right=D("6")), D("952"))

    def test_refused(self):
        for kwargs in ({"mode": "each", "left": D("500"), "right": D("462")},
                       {"mode": "each", "left": D("-1")},
                       {"mode": "percent", "percent": D("100")},
                       {"mode": "percent"}):
            with self.subTest(kwargs), self.assertRaises(EngineError):
                sheet_width(D("962"), **kwargs)


if __name__ == "__main__":
    unittest.main()
