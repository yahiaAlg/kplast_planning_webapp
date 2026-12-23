from django.contrib.auth.models import User
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse

from core.errors import ServiceError
from core.models import AuditLog
from cutting.forms import CompareForm, JobCreateForm
from cutting.planning import build_plan
from refdata import compatibility as rules
from refdata.forms import PsfParseForm
from refdata.models import Compatibility, LayoutTemplate


class CompatibilityTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_data", verbosity=0)
        cls.admin = User.objects.create_superuser("admin", password="x")

    def setUp(self):
        self.client.force_login(self.admin)
        self.url = reverse("refdata:compatibility")

    def cells(self):
        return {(r["product"].pk, c["sheet"].pk): c["state"]
                for r in rules.matrix(*rules.records()) for c in r["cells"]}

    def post(self, pair, value):
        return self.client.post(self.url, {f"c-{pair[0]}-{pair[1]}": value})

    def first(self, state):
        return next(pair for pair, found in self.cells().items() if found == state)

    def test_templates_make_pairs_compatible_without_entry(self):
        cells = self.cells()
        for t in LayoutTemplate.objects.filter(status="active"):
            self.assertEqual(cells[t.product_id, t.sheet_id], rules.TEMPLATE, str(t))
        self.assertFalse(Compatibility.objects.exists())

    def test_allow_block_and_return_to_auto(self):
        for state, value, expected in ((rules.NONE, "allowed", rules.DECLARED),
                                       (rules.TEMPLATE, "blocked", rules.BLOCKED)):
            pair = self.first(state)
            self.assertRedirects(self.post(pair, value), self.url)
            self.assertEqual(self.cells()[pair], expected)
            self.assertEqual(pair in rules.compatible_pairs(), expected == rules.DECLARED)
            self.post(pair, "")
            self.assertEqual(self.cells()[pair], state)
        self.assertFalse(Compatibility.objects.exists())
        self.assertTrue(AuditLog.objects.filter(action="delete").exists())

    def test_impossible_pair_stays_impossible(self):
        pair = self.first(rules.IMPOSSIBLE)
        self.post(pair, "allowed")
        self.assertEqual(self.cells()[pair], rules.IMPOSSIBLE)

    def test_bad_value_and_viewer_are_refused(self):
        pair = self.first(rules.NONE)
        self.assertEqual(self.post(pair, "maybe").status_code, 200)
        self.client.force_login(User.objects.create_user("v"))
        self.assertNotContains(self.client.get(self.url), "<select name=\"c-")
        self.assertEqual(self.post(pair, "allowed").status_code, 403)
        self.assertFalse(Compatibility.objects.exists())

    def test_blocked_pair_leaves_every_list_and_is_refused(self):
        template = LayoutTemplate.objects.filter(status="active").first()
        product, sheet = template.product, template.sheet
        key = (str(product.pk), str(sheet.pk))
        form = JobCreateForm()
        self.assertIn(key, {tuple(c[:2]) for c in form.compatibility()["combos"]})
        self.assertIn(key[0], rules.psf_data({})["pairs"][key[1]])
        Compatibility.objects.create(product=product, sheet=sheet, state="blocked")
        self.assertNotIn(key, {tuple(c[:2]) for c in form.compatibility()["combos"]})
        self.assertNotIn(key[0], rules.psf_data({})["pairs"].get(key[1], {}))
        for data, form_class in (
                ({"product_id": product.code, "sheet_id": sheet.internal_id}, CompareForm),
                ({"product": product.pk, "sheet": sheet.pk}, PsfParseForm)):
            self.assertIn(str(rules.BLOCKED_MESSAGE), str(form_class(data).errors))
        with self.assertRaisesMessage(ServiceError, str(rules.BLOCKED_MESSAGE)):
            build_plan(product, sheet, template.strategy, strict=True)

    def test_cascade_data_reaches_the_pages(self):
        for name, marker in (("psf_builder", "psf-compat"), ("template_create", 'id="compat"'),
                             ("format_create", "product-roles")):
            self.assertContains(self.client.get(reverse(f"refdata:{name}")), marker)
