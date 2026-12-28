"""Every record an Administrator deletion can reach must be known to core.records."""
from django.apps import apps
from django.db import models
from django.test import SimpleTestCase

from core import records


class CoverageTests(SimpleTestCase):
    def test_every_dependent_model_is_listed(self):
        for name in records.RECORDS:
            for link in apps.get_model(name)._meta.get_fields(include_hidden=True):
                if not (link.auto_created and (link.one_to_many or link.one_to_one)):
                    continue
                child = link.related_model._meta
                if child.auto_created or link.on_delete not in (models.CASCADE, models.PROTECT):
                    continue
                if (child.label_lower, link.field.name) not in records.DETACH:
                    with self.subTest(child.label_lower, via=name):
                        self.assertIn(child.label_lower, records.RECORDS)
