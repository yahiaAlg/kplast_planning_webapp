import json
from decimal import Decimal as D

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from refdata.models import CutReference, CuttingProduct, CatalogueVersion, LayoutTemplate, Sheet


class CalculationApiTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = User.objects.create_user("v")  # viewer: preview is open to every role
        version = CatalogueVersion.objects.create(number=1)
        cut = CutReference.objects.create(version=version, ref_type="2", cut="31", label_fr="END")
        cls.sheet = Sheet.objects.create(
            internal_id="SH-E65", nature="1", thickness=D("0.2"), profile="scroll", height=935,
            mean_width=D("981.2"), scroll_depth=D("40.8"), status="active")
        cls.product = CuttingProduct.objects.create(
            code="DP-END-65", geometry="disc", role="bottom", cut_reference=cut,
            blank_diameter=D("80.6"), status="active")
        LayoutTemplate.objects.create(
            product=cls.product, sheet=cls.sheet, strategy="STAGGERED_SCROLL", web=1,
            margin_side=D("1.5"), margin_top=D("1.5"), min_edge_clearance=1, status="active")

    def setUp(self):
        self.client.force_login(self.user)

    def post(self, name, body):
        return self.client.post(reverse(f"calc_api:{name}"), body,
                                content_type="application/json")

    def body(self, **changes):
        return json.dumps({"product_id": "DP-END-65", "sheet_id": "SH-E65",
                           "strategy": "STAGGERED_SCROLL", "quantity": "1000000",
                           "reject_allowance": "0.0075", **changes})

    def test_preview(self):
        data = self.post("calc_preview", self.body()).json()
        self.assertEqual(data["result"]["pieces_per_sheet"], 156)
        self.assertEqual(data["result"]["sheets"], 6459)
        self.assertEqual(data["result"]["surplus"], 7604)
        self.assertIsNone(data["psf_code"])
        self.assertIn("W-NOCODE", [w["code"] for w in data["warnings"]])

    def test_compare(self):
        data = self.post("calc_compare", self.body()).json()
        self.assertEqual(data["best_among_evaluated"], "STAGGERED_SCROLL")
        self.assertGreater(len(data["entries"]), 1)

    def test_errors(self):
        for body, field in ((self.body(sheet_id="NONE"), "sheet_id"),
                            (self.body(quantity="0"), "quantity"), ("[1]", "")):
            response = self.post("calc_preview", body)
            self.assertEqual(response.status_code, 400)
            self.assertEqual(response.json()["error"]["field"], field)
        LayoutTemplate.objects.all().delete()
        response = self.post("calc_compare", self.body())
        self.assertEqual((response.status_code, response.json()["error"]["code"]),
                         (422, "E-TEMPLATE"))
