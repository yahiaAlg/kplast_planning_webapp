"""Saved-entry list, search and detail (FS §5.6, §5.9)."""
from django.urls import reverse

from core.tests.stubs import stub_templates
from cutting.tests.test_variant import OtherArticleCase
from refdata.models import CatalogueVersion, FormerCode, PsfEntry


@stub_templates("cutting/entry_list.html", "cutting/entry_detail.html", "403.html")
class EntryViewTests(OtherArticleCase):
    def setUp(self):
        super().setUp()
        self.client.force_login(self.users["viewer"])

    def found(self, **query):
        response = self.client.get(reverse("cutting:entry_list"), query)
        return list(response.context["page_obj"])

    def detail(self, entry):
        return self.client.get(reverse("cutting:entry_detail", args=[entry.pk])).context

    def test_search_and_last_use_order(self):
        everything = self.found()
        self.assertEqual(len(everything), 13)
        self.order_on(self.listed.sheet.raw_material)
        self.order_on(self.listed.sheet.raw_material)
        first = self.found()[0]
        self.assertEqual((first, first.order_count), (self.listed, 2))
        self.assertIn(self.listed, self.found(q=self.listed.article_code))
        self.assertIn(self.listed, self.found(q=self.listed.designation[:12]))
        self.assertIn(self.listed, self.found(diameter="73", can_height="101"))
        self.assertNotIn(self.listed, self.found(can_height="90"))
        self.assertIn(self.listed, self.found(material=self.listed.sheet.raw_material.pk))
        other = self.material()
        self.assertEqual(self.found(material=other.pk), [])

    def test_archived_only_when_asked(self):
        PsfEntry.objects.filter(pk=self.listed.pk).update(status="archived")
        self.assertNotIn(self.listed, self.found())
        self.assertEqual(self.found(status="archived"), [self.listed])
        context = self.detail(self.listed)
        self.assertFalse(context["can_order"])

    def test_former_code_is_found_and_marked(self):
        version = CatalogueVersion.objects.filter(published_at__isnull=False).first()
        FormerCode.objects.create(entry=self.listed, code="D99999999", catalogue_version=version)
        self.assertEqual([(e, e.former_match) for e in self.found(q="d999")],
                         [(self.listed, "D99999999")])
        current = self.found(q=self.listed.article_code)
        self.assertEqual({e.former_match for e in current}, {""})

    def test_detail(self):
        context = self.detail(self.listed)
        self.assertEqual((context["pieces"], context["order_count"], context["can_order"],
                          context["can_validate"]), (36, 0, False, False))
        self.client.force_login(self.users["planner"])
        self.assertTrue(self.detail(self.listed)["can_order"])

    def test_every_loaded_entry_calculates(self):
        for entry in PsfEntry.objects.all():
            with self.subTest(str(entry)):
                self.assertIsNotNone(self.detail(entry)["plan"])
