"""Correcting a saved entry: a new one, the old one archived (FS §5.6)."""
from dataclasses import replace
from decimal import Decimal as D

from django.core.exceptions import ValidationError
from django.urls import reverse

from core.context import acting_as
from core.tests.stubs import stub_templates
from cutting import entries
from cutting.tests.test_variant import OtherArticleCase
from cutting.views_entries import _current_values
from refdata.models import PsfEntry


def as_typed(entry, **changes):
    values = {k: v for k, v in _current_values(entry).items() if v not in (None, "")}
    return entries.Dimensioning(material=entry.raw_material, **{**values, **changes})


class CorrectEntryTests(OtherArticleCase):
    def correct(self, d, entry=None, role="methods", confirmed=True):
        return entries.correct_entry(self.users[role], entry or self.listed, d,
                                     confirmed=confirmed)

    def test_every_loaded_entry_unchanged_is_refused(self):
        count = PsfEntry.objects.count()
        for entry in PsfEntry.objects.all():
            with self.subTest(entry=str(entry)):
                self.refused("E-INPUT", self.correct, as_typed(entry), entry=entry)
        self.assertEqual(PsfEntry.objects.count(), count)
        self.assertFalse(PsfEntry.objects.filter(status="archived").exists())

    def test_new_entry_and_old_one_archived(self):
        job = self.approved(self.order_on(self.listed.sheet.raw_material))
        d = as_typed(self.listed, can_height=D(100), flan_height=D("104.1"))
        self.refused("E-CONFIRM", self.correct, d, confirmed=False)
        self.listed.refresh_from_db()
        self.assertEqual(self.listed.status, "active")

        new = self.correct(d)
        self.listed.refresh_from_db()
        self.assertEqual((self.listed.status, new.status), ("archived", "draft"))
        self.assertEqual(new.product.can_height, 100)
        # The approved order keeps the old entry and cannot be released on it.
        self.assertEqual(job.current_revision.entry_link.entry, self.listed)
        self.refused("E-REF", self.release, job)
        self.refused("E-REF", self.correct, d)  # an archived entry is not corrected again

    def test_parameters_alone(self):
        new = self.correct(as_typed(self.listed, params={"t1": D("3.5")}))
        self.assertEqual((new.sheet, new.product), (self.listed.sheet, self.listed.product))
        self.assertNotEqual(new.template, self.listed.template)
        self.assertEqual(new.template.t1, D("3.5"))

    def test_roles(self):
        d = as_typed(self.listed, can_height=D(100))
        self.refused("E-ROLE", self.correct, d, role="planner")

    def test_no_edit_once_used_by_an_approved_plan(self):
        product, template = self.listed.product, self.listed.template
        product.can_height, template.t1 = D(100), D("3.5")
        product.full_clean()
        template.full_clean()
        self.approved(self.order_on(self.listed.sheet.raw_material))
        with self.assertRaises(ValidationError):
            product.full_clean()
        with self.assertRaises(ValidationError):
            template.full_clean()
        with acting_as(self.users["admin"]):
            product.full_clean()


@stub_templates("cutting/entry_correct.html", "cutting/entry_detail.html", "403.html")
class CorrectViewTests(OtherArticleCase):
    def url(self):
        return reverse("cutting:entry_correct", args=[self.listed.pk])

    def post(self, **changes):
        first = self.client.get(self.url()).context
        data = {}
        for form in (first["form"], first["layout_form"]):
            for name in form.fields:
                value = form.initial.get(name)
                if value not in (None, ""):
                    data[name] = str(value)
        return self.client.post(self.url(), {**data, **changes})

    def test_correction(self):
        self.client.force_login(self.users["methods"])
        response = self.post(can_height="100", flan_height="104.1")
        self.assertEqual(response.context["error"].code, "E-CONFIRM")
        response = self.post(can_height="100", flan_height="104.1", confirmed="on")
        new = PsfEntry.objects.latest("pk")
        self.assertRedirects(response, reverse("cutting:entry_detail", args=[new.pk]),
                             fetch_redirect_response=False)
        self.assertEqual(self.client.get(self.url()).status_code, 404)  # now archived

    def test_planner_is_refused(self):
        self.client.force_login(self.users["planner"])
        self.assertEqual(self.client.get(self.url()).status_code, 403)
