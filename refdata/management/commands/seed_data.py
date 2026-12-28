"""Load the initial reference data (requirements §17) into an empty database.

    python manage.py seed_data

`loaddata` is raw: model signals are skipped, so one audit entry records the load.
A second run is refused because it would overwrite later edits.
"""
from __future__ import annotations

from typing import Any
from pathlib import Path

from django.apps import apps
from django.core.files import File
from django.core.files.storage import default_storage
from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from core.audit import log_action
from estimation.models import ConsumptionRate, Machine, UnitPrice
from refdata.models import (CanFormat, CatalogueVersion, CuttingProduct, PsfEntry, RawMaterial,
                            RegisterItem, Sheet, SourceDocument)

FIXTURES = ("seed_v1_refdata", "seed_v1_estimation")
SEEDED = (CatalogueVersion, SourceDocument, RawMaterial, Sheet, CuttingProduct, CanFormat, PsfEntry,
          RegisterItem, ConsumptionRate, UnitPrice, Machine)


class Command(BaseCommand):
    help = "Charge les données de référence initiales (base vide uniquement)."

    def handle(self, *args: Any, **options: Any) -> None:
        found = [m._meta.label for m in SEEDED if m.objects.exists()]
        if found:
            raise CommandError("Données existantes, rien n'est chargé : " + ", ".join(found))
        with transaction.atomic():
            call_command("loaddata", *FIXTURES, verbosity=0)
            self._copy_images()
            log_action("seed", CatalogueVersion.objects.get(number=1),
                       after={"fixtures": list(FIXTURES)})
        self.stdout.write(self.style.SUCCESS("Données initiales chargées."))

    def _copy_images(self) -> None:
        """Put each drawing image where its record points; existing files are kept."""
        folder = Path(apps.get_app_config("refdata").path) / "seed_images"
        for document in SourceDocument.objects.all():
            for field in (document.preview, document.file):
                if field and not default_storage.exists(field.name):
                    with open(folder / Path(field.name).name, "rb") as handle:
                        default_storage.save(field.name, File(handle))
