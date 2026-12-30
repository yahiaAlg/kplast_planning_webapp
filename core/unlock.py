"""Lifts the database and model locks, for the Django admin and `manage.py flush` only.
The application's own pages never call this."""
from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager

from django.db import DEFAULT_DB_ALIAS, connections, transaction

from core.context import journal_unlocked

JOURNAL = "core_auditlog"


@contextmanager
def unlocked(*tables: str, using: str = DEFAULT_DB_ALIAS) -> Iterator[None]:
    """Switch off the triggers of `tables` for this block. It is one transaction, so an
    error rolls everything back, triggers included."""
    connection = connections[using]
    token = journal_unlocked.set(True)
    try:
        with transaction.atomic(using=using), connection.cursor() as cursor:
            if connection.vendor == "postgresql":
                # ALTER TABLE refuses a table with foreign-key checks still pending
                cursor.execute("SET CONSTRAINTS ALL IMMEDIATE")
                for table in tables:
                    cursor.execute(f"ALTER TABLE {table} DISABLE TRIGGER USER")
                yield
                for table in tables:
                    cursor.execute(f"ALTER TABLE {table} ENABLE TRIGGER USER")
                cursor.execute("SET CONSTRAINTS ALL DEFERRED")
            else:
                marks = ", ".join(["%s"] * len(tables))
                cursor.execute("SELECT name, sql FROM sqlite_master WHERE type = 'trigger' "
                               f"AND tbl_name IN ({marks})", tables)
                triggers = cursor.fetchall()
                for name, _ in triggers:
                    cursor.execute(f"DROP TRIGGER {name}")
                yield
                for _, sql in triggers:
                    cursor.execute(sql)
    finally:
        journal_unlocked.reset(token)
