from django.db import migrations

SQL = """
CREATE FUNCTION lock_audit_log() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'audit log is append-only';
END $$;
CREATE TRIGGER lock_audit_log BEFORE UPDATE OR DELETE ON core_auditlog
    FOR EACH ROW  EXECUTE FUNCTION lock_audit_log();
"""
REVERSE = "DROP TRIGGER lock_audit_log ON core_auditlog; DROP FUNCTION lock_audit_log();"


def forward(apps, schema_editor):
    if schema_editor.connection.vendor == "postgresql":
        schema_editor.execute(SQL, params=None)
        return
    for event in ("UPDATE", "DELETE"):  # SQLite (dev mode): one trigger per event
        schema_editor.execute(
            f"CREATE TRIGGER lock_audit_log_{event.lower()} BEFORE {event} ON core_auditlog "
            "FOR EACH ROW BEGIN SELECT RAISE(ABORT, 'audit log is append-only'); END", params=None)


def backward(apps, schema_editor):
    if schema_editor.connection.vendor == "postgresql":
        schema_editor.execute(REVERSE, params=None)
        return
    for event in ("update", "delete"):
        schema_editor.execute(f"DROP TRIGGER lock_audit_log_{event}", params=None)


class Migration(migrations.Migration):
    dependencies = [("core", "0001_initial")]
    operations = [migrations.RunPython(forward, backward)]
