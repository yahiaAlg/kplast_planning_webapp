"""Django's flush, able to empty the locked tables. PostgreSQL empties them with TRUNCATE,
which does not fire the row triggers; SQLite deletes row by row, so they are lifted."""
from __future__ import annotations

from typing import Any

from django.core.management.commands import flush
from django.db import connections

from core.unlock import JOURNAL, unlocked


class Command(flush.Command):
    def handle(self, **options: Any) -> None:
        using = options["database"]
        if connections[using].vendor != "sqlite":
            super().handle(**options)
            return
        with unlocked(JOURNAL, "cutting_planrevision", using=using):
            super().handle(**options)
