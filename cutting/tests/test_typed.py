"""Starting from typed dimensions: the article is found, else offered (FS §10.1)."""
from decimal import Decimal as D
from urllib.parse import parse_qs, urlsplit

from django.urls import reverse

from core.tests.stubs import stub_templates
from cutting.tests.test_variant import OtherArticleCase
from refdata.models import RawMaterial, Sheet


@stub_templates("cutting/wizard_typed.html", "cutting/wizard_check.html", "403.html",
                "refdata/material_form.html")
class TypedDimensionsTests(OtherArticleCase):
    def setUp(self):
        super().setUp()
        self.client.force_login(self.users["planner"])
        self.article = self.listed.sheet.raw_material
        product, sheet = self.listed.product, self.listed.sheet
        self.typed = {
            "nature": self.article.nature, "thickness": str(self.article.thickness),
            "sheet_width": str(sheet.width), "sheet_length": str(sheet.length), "part": "body",
            "diameter": str(product.diameter), "can_height": str(product.can_height),
            "flan_height": str(product.welding_height), "flan_length": str(product.blank_length)}
        self.url = reverse("cutting:wizard_typed")
        self.check = reverse("cutting:wizard_check")

    def post(self, **changes):
        return self.client.post(self.url, {**self.typed, **changes})

    def state(self):
        return self.client.session["wizard"]

    def assert_at_check(self, response, material):
        self.assertRedirects(response, self.check, fetch_redirect_response=False)
        self.assertEqual(self.state()["material"], material.pk)
        context = self.client.get(self.check).context
        self.assertEqual((context["result"].kind, context["entry"]), ("match", self.listed))

    def test_the_only_article_is_taken(self):
        RawMaterial.objects.exclude(pk=self.article.pk).update(status="archived")
        self.assert_at_check(self.post(), self.article)

    def test_several_articles_are_listed_and_one_chosen(self):
        other = self.material(width=self.listed.sheet.width, sheet_length=self.listed.sheet.length)
        found = [s.material for s in self.post().context["candidates"]]
        self.assertIn(self.article, found)
        self.assertIn(other, found)
        self.assert_at_check(self.post(material=other.pk), other)

    def test_missing_article_is_added_with_the_typed_values(self):
        context = self.post(sheet_width="700").context
        self.assertEqual((context["candidates"], set(context["add"])), ([], {"coil", "bundle"}))
        url = context["add"]["bundle"]
        initial = self.client.get(url).context["form"].initial
        self.assertEqual((initial["width"], initial["sheet_length"], initial["profile"]),
                         ("700", str(int(self.listed.sheet.length)), "rect"))
        data = {k: v[0] for k, v in parse_qs(urlsplit(url).query).items() if k != "next"}
        response = self.client.post(url, data)
        material = RawMaterial.objects.latest("pk")
        self.assertRedirects(response, f"{self.url}?material={material.pk}",
                             fetch_redirect_response=False)
        response = self.client.get(response.url)
        self.assertRedirects(response, self.check, fetch_redirect_response=False)
        self.assertEqual(self.state()["material"], material.pk)

    def test_coil_trimmed_to_the_typed_width_keeps_its_margins(self):
        coil = self.material("coil", width=930)
        Sheet.objects.create(
            internal_id="SH-T", raw_material=coil, nature=coil.nature, grade=coil.grade,
            thickness=coil.thickness, profile="rect", width=D(910), length=D(905),
            margin_mode="both", margin_left=D(10))
        self.post(sheet_width="910", sheet_length="905")
        state = self.state()
        self.assertEqual((state["material"], state["dimensions"]["margin_mode"],
                          state["dimensions"]["margin_left"]), (coil.pk, "both", "10"))

    def test_near_size_is_taken_and_far_one_is_not(self):
        RawMaterial.objects.exclude(pk=self.article.pk).update(status="archived")
        near = str(self.article.width + D("0.5"))
        self.assertRedirects(self.post(sheet_width=near), self.check,
                             fetch_redirect_response=False)
        far = str(self.article.width + 3)
        self.assertEqual(self.post(sheet_width=far).context["candidates"], [])

    def test_errors_and_roles(self):
        self.assertEqual(self.post(flan_height="").status_code, 400)
        self.assertEqual(self.post(sheet_length="").status_code, 400)
        self.client.force_login(self.users["viewer"])
        self.assertEqual(self.client.get(self.url).status_code, 403)
