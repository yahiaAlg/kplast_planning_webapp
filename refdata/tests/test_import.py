from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from core.tests.stubs import stub_templates
from refdata.models import CatalogueVersion, CutReference, CuttingProduct, DimensionCode, Sheet


@stub_templates("refdata/psf_import.html")
class ArticleCodeImportTests(TestCase):
    url = reverse("refdata:psf_import")

    @classmethod
    def setUpTestData(cls):
        cls.version = CatalogueVersion.objects.create(number=1)
        dimensions = {code: DimensionCode.objects.create(
            version=cls.version, code=code, label=code) for code in ("04", "06")}
        cuts = {cut: CutReference.objects.create(
            version=cls.version, ref_type="1", cut=cut, label_fr=cut) for cut in ("03", "04")}
        Sheet.objects.create(internal_id="SH-B101", nature="1", thickness=1, profile="rect",
                             width=952, length=926, dimension_code=dimensions["04"])
        CuttingProduct.objects.create(
            code="FP-73-101", geometry="rectangle", role="body", cut_reference=cuts["03"],
            welding_height=1, blank_length=1)

    def publish(self):
        self.version.published_at = timezone.now()
        self.version.save()

    def post(self, text, name="codes.csv"):
        return self.client.post(self.url, {"file": SimpleUploadedFile(name, text.encode())})

    def login(self, role):
        user = User.objects.create_user(role)
        user.profile.role = role
        user.profile.save()
        self.client.force_login(user)

    def test_failing_codes_are_rejected_and_listed(self):
        self.publish()
        self.login("methods")
        response = self.post("\ufeffcode;sheet;product\n"
                             "D04110311;SH-B101;FP-73-101\n"
                             "D04110411;SH-B101;FP-73-101\n"  # V-10
                             "\n"
                             "D06110511;;\n"  # V-11
                             "D04110311;SH-??;\n")
        self.assertRedirects(response, self.url, fetch_redirect_response=False)
        report = self.client.get(self.url).context["report"]
        self.assertEqual((report["total"], report["catalogue_version"]), (4, 1))
        self.assertEqual([r["line"] for r in report["accepted"]], [2])
        rejected = {r["line"]: (r["code"], [e["code"] for e in r["errors"]])
                    for r in report["rejected"]}
        self.assertEqual(rejected, {3: ("D04110411", ["E-CODE-CUT"]),
                                    5: ("D06110511", ["E-CODE-CUT"]),
                                    6: ("D04110311", ["E-INPUT"])})
        self.assertIsNone(self.client.get(self.url).context["report"])  # shown once
        self.assertFalse(Sheet.objects.filter(internal_id="SH-??").exists())

    def test_refusals(self):
        self.login("methods")
        self.assertEqual(self.post("code\nD04110311\n").status_code, 400)  # not published
        self.publish()
        for text, name in (("sheet\nSH-B101\n", "a.csv"), ("code\n", "a.csv"),
                           ("code\nx\n", "a.txt")):
            response = self.post(text, name)
            self.assertEqual(response.status_code, 400, text)
            self.assertTrue(response.context["form"].errors)

    def test_needs_reference_rights(self):
        self.login("planner")
        self.assertEqual(self.client.get(self.url).status_code, 403)
