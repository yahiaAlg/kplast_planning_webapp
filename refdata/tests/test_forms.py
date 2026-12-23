from django.test import TestCase
from django.utils import timezone

from core.forms import CompanyInformationForm
from core.models import CompanyInformation
from engine import psf
from refdata.forms import (CanFormatForm, CatalogueFilterForm, CuttingProductForm,
                           FormatPartFormSet, LayoutTemplateForm, PsfGenerateForm, SheetForm)
from refdata.models import CatalogueVersion, CutReference, CuttingProduct, DimensionCode, Sheet


class FormTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.version = CatalogueVersion.objects.create(number=1)
        DimensionCode.objects.create(version=cls.version, code="11", label="E65")
        cls.disc = CutReference.objects.create(version=cls.version, ref_type="2", cut="31",
                                               label_fr="END 65")
        cls.version.published_at = timezone.now()
        cls.version.save()
        cls.sheet = Sheet.objects.create(internal_id="SH-E65", nature="1", thickness="0.2",
                                         profile="scroll", height=935, mean_width="981.2")

    def test_sheet_profile_fields(self):
        data = {"internal_id": "S1", "nature": "1", "thickness": "0.2", "profile": "rect",
                "height": "10", "status": "draft"}
        form = SheetForm(data)
        self.assertFalse(form.is_valid())
        self.assertEqual(set(form.errors), {"width", "length"})
        self.assertIn("is-invalid", form["width"].as_widget())
        form = SheetForm({**data, "width": "900", "length": "800"})
        self.assertTrue(form.is_valid(), form.errors)
        self.assertIsNone(form.save().height)

    def test_product_cut_matches_geometry(self):
        form = CuttingProductForm({
            "code": "P", "geometry": "rectangle", "role": "body", "cut_reference": self.disc.pk,
            "welding_height": "105.1", "blank_length": "229.97", "cans_per_blank": 1,
            "reserve_band": "2.5", "status": "draft"})
        self.assertEqual(set(form.errors), {"cut_reference"})

    def test_template_strategy_and_proof(self):
        product = CuttingProduct.objects.create(
            code="END", geometry="disc", role="bottom", cut_reference=self.disc,
            blank_diameter="80.6")
        form = LayoutTemplateForm({"product": product.pk, "sheet": self.sheet.pk,
                                   "strategy": "FLAN_GUILLOTINE", "validation": "drawing",
                                   "status": "draft"})
        self.assertEqual(set(form.errors),
                         {"strategy", "t1", "t2", "drawing", "expected_count"})

    def test_two_piece_has_no_bottom(self):
        parent = CanFormatForm({"name": "DRD", "type": "2P", "status": "draft"})
        self.assertTrue(parent.is_valid())
        data = {"parts-TOTAL_FORMS": 1, "parts-INITIAL_FORMS": 0, "parts-0-role": "bottom",
                "parts-0-source": "bought", "parts-0-diameter": "65"}
        formset = FormatPartFormSet(data, instance=parent.instance, prefix="parts")
        self.assertFalse(formset.is_valid())
        self.assertTrue(formset.non_form_errors())

    def test_psf_choices_and_filters(self):
        catalogue = psf.Catalogue({"11": "E65"}, {"31": ("2", "END 65")})
        form = PsfGenerateForm({"dimension": "11", "nature": "1", "ref_type": "2", "cut": "31",
                                "execution": "2"}, catalogue=catalogue)
        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(CatalogueFilterForm({"version": 1}).apply(
            DimensionCode.objects.all()).count(), 1)
        self.assertEqual(CatalogueFilterForm({"nature": "2"}).apply(
            Sheet.objects.all()).count(), 0)

    def test_company_rates(self):
        form = CompanyInformationForm({"country": "Algérie", "vat_rate": "190",
                                       "vat_reduced_rate": "9"},
                                      instance=CompanyInformation.load())
        self.assertEqual(set(form.errors), {"vat_rate"})
