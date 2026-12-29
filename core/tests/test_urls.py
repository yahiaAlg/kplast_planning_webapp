import re

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import get_resolver, reverse

from core.models import Profile
from core.phases import PHASES

APPS = ("core", "refdata", "psf_api", "calc_api", "cutting", "estimation")


def routes():
    """(namespaced name, kwargs) of every application URL."""
    for namespace in APPS:
        _prefix, resolver = get_resolver().namespace_dict[namespace]
        for pattern in resolver.url_patterns:
            yield f"{namespace}:{pattern.name}", dict.fromkeys(pattern.pattern.converters, 1)


class UrlTests(TestCase):
    def test_every_route_resolves_and_needs_a_session(self):
        for name, kwargs in routes():
            if name == "core:login":
                continue
            with self.subTest(name):
                url = reverse(name, kwargs=kwargs)
                response = self.client.get(url)
                expected = 403 if url.startswith("/api/") else 302
                self.assertEqual(response.status_code, expected)

    def test_phase_menu(self):
        names = [url for phase in PHASES for _label, url in phase.menu]
        self.assertEqual(len([reverse(n) for n in names]), 4)

    def test_menu_is_short_for_daily_roles(self):
        """FS §13: reference and settings screens are for Methods and Administrator."""
        daily = ["cutting:dashboard", "cutting:job_list", "refdata:material_list",
                 "cutting:entry_list", "cutting:report_list"]
        estimates = ["estimation:estimate_list", "estimation:price_list"]
        methods = [*daily, "cutting:wizard_material", "cutting:plan_list", *estimates,
                   "estimation:rate_list", "estimation:machine_list", "refdata:sheet_list",
                   "refdata:product_list", "refdata:compatibility", "refdata:format_list",
                   "refdata:psf_builder", "refdata:drawing_list", "refdata:register_list",
                   "core:audit_log", "refdata:list_index"]
        settings = ["admin:auth_user_changelist", "core:company_information"]
        expected = {
            "planner": [*daily, "cutting:wizard_material"], "operator": daily,
            "manager": daily, "viewer": daily, "purchasing": [*daily, *estimates],
            "methods": methods, "admin": [*methods, *settings]}
        for role, names in expected.items():
            with self.subTest(role):
                user = User.objects.create_user(role)
                Profile.objects.filter(user=user).update(role=role)
                self.client.force_login(User.objects.get(pk=user.pk))
                page = self.client.get(reverse("cutting:report_list")).content.decode()
                menu = page[page.index("<nav"):page.index("</nav>")]
                self.assertEqual(sorted(re.findall(r'href="([^"]+)"', menu)),
                                 sorted(reverse(name) for name in names))
                self.assertEqual("Référentiel</summary>" in menu, role in ("methods", "admin"))
