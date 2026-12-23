from django.db import migrations

SQL = """
CREATE FUNCTION lock_released_revision() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'released plan revision is immutable';
END $$;
CREATE TRIGGER lock_released_revision BEFORE UPDATE OR DELETE ON cutting_planrevision
    FOR EACH ROW WHEN (OLD.released_at IS NOT NULL) EXECUTE FUNCTION lock_released_revision();
"""
REVERSE = "DROP TRIGGER lock_released_revision ON cutting_planrevision; DROP FUNCTION lock_released_revision();"


def forward(apps, schema_editor):
    if schema_editor.connection.vendor == "postgresql":
        schema_editor.execute(SQL, params=None)
        return
    for event in ("UPDATE", "DELETE"):  # SQLite (dev mode): one trigger per event
        schema_editor.execute(
            f"CREATE TRIGGER lock_released_revision_{event.lower()} BEFORE {event} ON cutting_planrevision "
            "FOR EACH ROW WHEN OLD.released_at IS NOT NULL BEGIN SELECT RAISE(ABORT, 'released plan revision is immutable'); END", params=None)


def backward(apps, schema_editor):
    if schema_editor.connection.vendor == "postgresql":
        schema_editor.execute(REVERSE, params=None)
        return
    for event in ("update", "delete"):
        schema_editor.execute(f"DROP TRIGGER lock_released_revision_{event}", params=None)


class Migration(migrations.Migration):
    dependencies = [("cutting", "0001_initial")]
    operations = [migrations.RunPython(forward, backward)]
