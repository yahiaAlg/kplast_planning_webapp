from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import get_resolver, reverse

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
        self.assertEqual(len([reverse(n) for n in names]), 3)
