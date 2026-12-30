"""Smart detection at wizard step 1 (update 3.5, S1-S3)."""
from urllib.parse import parse_qs, urlsplit

from django.urls import reverse

from cutting.tests.test_variant import OtherArticleCase
from refdata.models import RawMaterial

WANTED = "Fer Blanc Nu B 0,15x926mm"


class MaterialSearchTests(OtherArticleCase):
    url = reverse("calc_api:material_search")

    def search(self, role="planner", **query):
        self.client.force_login(self.users[role])
        return self.client.get(self.url, query)

    def labels(self, found):
        return [m["label"] for m in found["materials"]]

    def test_one_match_with_comma_or_point_and_within_a_millimetre(self):
        for thickness, width in (("0,15", "926"), ("0.15", "926"), ("0,15", "925,5")):
            found = self.search(thickness=thickness, width=width).json()
            article = RawMaterial.objects.get(pk=found["match"])
            self.assertEqual(article.designation, WANTED)
            self.assertEqual(self.labels(found), [str(article)])
            self.assertIn(WANTED, found["message"])
            self.assertEqual((found["closest"], found["add"]), ([], None))

    def test_several_are_listed_and_none_chosen(self):
        found = self.search(thickness="0,15").json()
        self.assertEqual((found["match"], len(found["materials"])), (None, 2))
        self.assertIn("2 matières", found["message"])

    def test_no_filter_lists_every_live_article(self):
        RawMaterial.objects.filter(designation=WANTED).update(status="archived")
        found = self.search().json()
        live = RawMaterial.objects.exclude(status="archived").count()
        self.assertEqual((len(found["materials"]), found["match"], found["message"]),
                         (live, None, ""))
        self.assertIsNone(self.search(thickness="0,15", width="926").json()["match"])

    def test_bundles_follow_the_form_filter(self):
        bundle = self.material()  # 0,16 x 952, like the coil of the same size
        self.assertEqual(len(self.search(thickness="0,16", width="952").json()["materials"]), 2)
        found = self.search(thickness="0,16", width="952", supply_form="bundle").json()
        self.assertEqual(found["match"], bundle.pk)

    def test_nothing_found_says_what_proposes_and_offers_to_add(self):
        found = self.search(thickness="0,15", width="940").json()
        self.assertEqual((found["materials"], found["match"]), ([], None))
        self.assertEqual(found["message"], "Aucune matière 0,15 × 940 mm")
        self.assertEqual(found["closest"][0],
                         {"thickness": "0,15", "width": "926", "label": "0,15 × 926 mm"})
        query = parse_qs(urlsplit(found["add"]["page"]).query)
        self.assertEqual(query, {"thickness": ["0.15"], "width": ["940"], "next": ["wizard"]})

    def test_message_and_proposals_keep_the_chosen_form_and_steel(self):
        found = self.search(thickness="0,15", nature="2").json()
        self.assertTrue(found["message"].startswith("Aucune matière d’épaisseur 0,15 mm ("))
        eccs = {f"{t.normalize():f}".replace(".", ",") for t in RawMaterial.objects.filter(
            nature="2").values_list("thickness", flat=True)}
        self.assertLessEqual({p["thickness"] for p in found["closest"]}, eccs)

    def test_popup_is_filled_with_the_typed_values(self):
        add = self.search(thickness="0,15", width="940").json()["add"]["popup"]
        form = self.client.get(add).context["form"]
        self.assertEqual((form["thickness"].value(), form["width"].value()), ("0.15", "940"))
        response = self.client.post(add, {"supply_form": "coil", "nature": "1",
                                          "thickness": "0.15", "width": "940"})
        self.assertEqual(response.status_code, 200)
        found = self.search(thickness="0,15", width="940").json()
        self.assertEqual(str(found["match"]), response.json()["value"])

    def test_unreadable_value_and_refused_users(self):
        response = self.search(width="abc")
        self.assertEqual((response.status_code, response.json()["error"]["field"]),
                         (400, "width"))
        self.assertEqual(self.search("viewer").status_code, 403)
        self.client.logout()
        self.assertEqual(self.client.get(self.url).status_code, 403)
        self.client.force_login(self.users["planner"])
        self.assertEqual(self.client.post(self.url).status_code, 405)

    def test_screen_without_script_takes_a_comma_and_keeps_its_exact_filter(self):
        self.client.force_login(self.users["planner"])
        response = self.client.get(reverse("cutting:wizard_material"),
                                   {"thickness": "0,15", "width": "926"})
        self.assertEqual([a.designation for a in
                          response.context["form"].fields["material"].queryset], [WANTED])
        for text in ('id="material-filter"', 'id="material-found"', "js/materials.js",
                     'inputmode="decimal"', self.url):
            self.assertContains(response, text)
