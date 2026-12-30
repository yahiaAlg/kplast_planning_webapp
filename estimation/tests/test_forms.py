from django.test import TestCase

from estimation.forms import (ConsumptionRateForm, DemandFormSet, EstimateForm, MachineForm,
                              UnitPriceForm)
from refdata.models import CanFormat


class EstimationFormTests(TestCase):
    rate = {"material": "copper_wire", "basis": "g_can", "value": "1.353", "source": "b",
            "effective_from": "2026-10-15", "status": "active"}

    def test_rate_basis_and_duplicate(self):
        bad = ConsumptionRateForm({**self.rate, "basis": "g_m2"})
        self.assertEqual(set(bad.errors), {"basis"})
        form = ConsumptionRateForm(self.rate)
        self.assertTrue(form.is_valid(), form.errors)
        form.save()
        duplicate = ConsumptionRateForm(self.rate)
        self.assertFalse(duplicate.is_valid())
        self.assertTrue(duplicate.non_field_errors())

    def test_price_currency_and_unit(self):
        form = UnitPriceForm({"material": "tinplate", "unit": "pc", "amount": "1",
                              "currency": "EUR", "source": "x", "effective_from": "2026-10-15",
                              "status": "draft"})
        self.assertEqual(set(form.errors), {"currency", "unit"})

    def test_machine_limits(self):
        data = {"kind": "shear", "name": "H", "operation": "cut", "status": "draft"}
        self.assertTrue(MachineForm({**data, "limits": ""}).is_valid())
        self.assertFalse(MachineForm({**data, "limits": '{"width": [9, 1]}'}).is_valid())

    def test_estimate_inputs(self):
        can = CanFormat.objects.create(name="F", type="3P", status="active")
        header = EstimateForm({"name": "B", "shifts": 2, "hours_per_shift": "7",
                               "days_per_month": 22, "efficiency": "0.8"})
        self.assertTrue(header.is_valid(), header.errors)
        row = {"month": "2027-01", "can_format": can.pk, "cans": 10, "top_source": "bought"}
        data = {"d-TOTAL_FORMS": 2, "d-INITIAL_FORMS": 0}
        data.update({f"d-{i}-{k}": v for i in (0, 1) for k, v in row.items()})
        formset = DemandFormSet(data, prefix="d")
        self.assertFalse(formset.is_valid())  # same month and format twice
        formset = DemandFormSet({**data, "d-1-month": "2027-02"}, prefix="d")
        self.assertTrue(formset.is_valid(), formset.errors)
        self.assertEqual(formset.rows()[0]["sources"], {"top": "bought"})

    def test_deleted_lines_are_ignored(self):
        can = CanFormat.objects.create(name="F", type="3P", status="active")
        data = {"d-TOTAL_FORMS": 2, "d-INITIAL_FORMS": 0, "d-0-DELETE": "on",
                "d-1-month": "2027-01", "d-1-can_format": can.pk, "d-1-cans": 10}
        formset = DemandFormSet(data, prefix="d")  # first line left blank and deleted
        self.assertTrue(formset.is_valid(), formset.errors)
        self.assertEqual(len(formset.rows()), 1)
