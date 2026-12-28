"""Coil articles for the 17 initial sheets (FS §6.4), on a database that already has them.
An empty database is left alone: the seed fixture holds the same records.

Confirmed corrections applied on the way: SH-E65-CR is 0.20 mm (V-06); SH-O65 and SH-O70 are
ECCS (§6.4) and record the margins of their 805 and 856 mm coils. A sheet that no longer has
its seeded values is left unlinked and listed, never overwritten."""
from decimal import Decimal

from django.db import migrations

from engine.material import designation

# sheet, profile, SW or H, seeded t, t, seeded nature, nature, temper, coil width, margins,
# purchase wording (workbook Feuil2)
SHEETS = (
    ("SH-B52", "rect", "926", ".15", ".15", "1", "1", "TH550", "926",
     None,
     "FER blanc nu EN10202-TH550-CA-ST-E2,8/2,8-SP-311-0,15x926"),
    ("SH-B65", "rect", "854", ".15", ".15", "1", "1", "TH550", "854",
     None,
     "FER blanc nu EN10202-TH550-CA-ST-E2,8/2,8-SP-311-0,15x854"),
    ("SH-B101", "rect", "952", ".16", ".16", "1", "1", "TH550", "952",
     None,
     "FER blanc nu EN10202-TH550-CA-ST-E2,8/2,8-SP-311-0,16x952"),
    ("SH-B106", "rect", "996", ".16", ".16", "1", "1", "TH550", "996",
     None,
     "FER blanc nu EN10202-TH550-CA-ST-E2,8/2,8-SP-311-0,16x996"),
    ("SH-B99", "rect", "919", ".17", ".17", "1", "1", "TH550", "919",
     None,
     "FER blanc nu EN10202-TH550-CA-ST-E2,8/2,8-SP-311-0,17x919"),
    ("SH-D83", "scroll", "940", ".17", ".17", "1", "1", "TH550", "940",
     None,
     "FER blanc nu EN10202-TH550-CA-ST-E2,8/2,8-SP-311-0,17x940"),
    ("SH-D65", "scroll", "832", ".17", ".17", "1", "1", "TH580", "832",
     None,
     "FER blanc nu EN10202-TH580-CA-ST-E2,8/2,8-SP-311-0,17x832"),
    ("SH-E52", "scroll", "900", ".19", ".19", "1", "1", "", "900",
     None,
     ""),
    ("SH-E65", "scroll", "935", ".20", ".20", "1", "1", "", "935",
     None,
     ""),
    ("SH-E73", "scroll", "870", ".19", ".19", "1", "1", "T4", "870",
     None,
     ""),
    ("SH-E99", "scroll", "828", ".20", ".20", "1", "1", "T4", "828",
     None,
     ""),
    ("SH-E52-CR", "scroll", "900", ".19", ".19", "2", "2", "TH415", "900",
     None,
     "FER ECCS NU EN 10202-TH415-CA-ECCS-0.19x900"),
    ("SH-E65-CR", "scroll", "935", ".19", ".20", "2", "2", "TH415", "935",
     None,
     "FER ECCS NU EN 10202-TH415-CA-ECCS-0.20x935"),
    ("SH-E73-CR", "scroll", "870", ".19", ".19", "2", "2", "TH415", "870",
     None,
     "FER ECCS NU EN 10202-TH415-CA-ECCS-0.19x870"),
    ("SH-E99-CR", "scroll", "828", ".20", ".20", "2", "2", "TH435", "828",
     None,
     "FER ECCS NU EN 10202-TH435-CA-ECCS-0.20x828"),
    ("SH-O65", "scroll", "804.801", ".18", ".18", "1", "2", "TH415", "805",
     ("0.100", "0.099"),
     "Fer ECCS nu EN 10202-TH415-CA-ECCS-0.18x805"),
    ("SH-O70", "scroll", "855.517", ".18", ".18", "1", "2", "TH415", "856",
     ("0.242", "0.241"),
     "FER ECCS NU EN 10202-TH415-CA-ECCS-0.18x856"),
)


def link(apps, schema_editor):
    db = schema_editor.connection.alias
    Sheet = apps.get_model("refdata", "Sheet")
    RawMaterial = apps.get_model("refdata", "RawMaterial")
    AuditLog = apps.get_model("core", "AuditLog")
    skipped = []
    for (name, profile, size, old_t, new_t, old_nature, nature, temper, coil, margins,
         description) in SHEETS:
        sheet = Sheet.objects.using(db).filter(internal_id=name, raw_material=None).first()
        if sheet is None:
            continue
        if (sheet.profile != profile
                or (sheet.width if profile == "rect" else sheet.height) != Decimal(size)
                or sheet.thickness not in (Decimal(old_t), Decimal(new_t))
                or sheet.nature not in (old_nature, nature)):
            skipped.append(name)
            continue
        changes = {}
        if sheet.thickness != Decimal(new_t):
            changes["thickness"] = (str(sheet.thickness), new_t)
            sheet.thickness = Decimal(new_t)
        if sheet.nature != nature:
            changes["nature"] = (sheet.nature, nature)
            sheet.nature = nature
        if changes and sheet.status == "active":
            sheet.version += 1
        if margins:
            sheet.margin_mode = "each"
            sheet.margin_left, sheet.margin_right = map(Decimal, margins)
        article = RawMaterial.objects.using(db).create(
            supply_form="coil", nature=nature, grade=temper, thickness=Decimal(new_t),
            width=Decimal(coil), description=description, status=sheet.status,
            hs_code="7210121000" if nature == "1" else "7210501000",
            designation=designation(nature, "coil", Decimal(new_t), Decimal(coil)))
        sheet.raw_material = article
        sheet.save(using=db)
        AuditLog.objects.using(db).create(
            action="migration", entity="refdata.Sheet", entity_id=str(sheet.pk),
            before={k: v[0] for k, v in changes.items()} or None,
            after={"raw_material_id": article.pk, **{k: v[1] for k, v in changes.items()}})
    if skipped:
        print("\n  Feuilles modifiées depuis le chargement, à rattacher à la main : "
              + ", ".join(skipped))


class Migration(migrations.Migration):
    dependencies = [("core", "0003_purgelock"), ("refdata", "0003_raw_material")]
    operations = [migrations.RunPython(link, migrations.RunPython.noop)]
