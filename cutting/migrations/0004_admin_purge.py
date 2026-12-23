"""The lock on released revisions steps aside while core_purgelock holds a row
(a confirmed administrator deletion, core.records.purging). The row is never committed."""
from django.db import migrations

POSTGRES = """
CREATE OR REPLACE FUNCTION lock_released_revision() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF EXISTS (SELECT 1 FROM core_purgelock) THEN
        IF TG_OP = 'DELETE' THEN RETURN OLD; END IF;
        RETURN NEW;
    END IF;
    RAISE EXCEPTION 'released plan revision is immutable';
END $$;
"""
POSTGRES_REVERSE = """
CREATE OR REPLACE FUNCTION lock_released_revision() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'released plan revision is immutable';
END $$;
"""


def _sqlite(schema_editor, extra):
    for event in ("UPDATE", "DELETE"):
        name = f"lock_released_revision_{event.lower()}"
        schema_editor.execute(f"DROP TRIGGER IF EXISTS {name}", params=None)
        schema_editor.execute(
            f"CREATE TRIGGER {name} BEFORE {event} ON cutting_planrevision "
            f"FOR EACH ROW WHEN OLD.released_at IS NOT NULL{extra} "
            "BEGIN SELECT RAISE(ABORT, 'released plan revision is immutable'); END", params=None)


def forward(apps, schema_editor):
    if schema_editor.connection.vendor == "postgresql":
        schema_editor.execute(POSTGRES, params=None)
    else:
        _sqlite(schema_editor, " AND NOT EXISTS (SELECT 1 FROM core_purgelock)")


def backward(apps, schema_editor):
    if schema_editor.connection.vendor == "postgresql":
        schema_editor.execute(POSTGRES_REVERSE, params=None)
    else:
        _sqlite(schema_editor, "")


class Migration(migrations.Migration):
    dependencies = [("cutting", "0003_approval_snapshot"), ("core", "0003_purgelock")]
    operations = [migrations.RunPython(forward, backward)]
