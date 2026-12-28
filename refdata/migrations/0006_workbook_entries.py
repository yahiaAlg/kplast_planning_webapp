"""The 13 workbook entries (FS §4.5, §5.6) and register items V-39 to V-49 (FS §18), on a
database that already has data. An empty database is left alone: the seed fixture holds the same
records. A line whose sheet or product no longer has its seeded dimensions gets no entry and is
listed; an existing register reference is kept as it is."""
from decimal import Decimal

from django.db import migrations

from engine.match import DimensionSet

# product, sheet, article code, designation, seeded dimension set (field order of DimensionSet)
LINES = (
    ('FP-52-73', 'SH-B52', 'D02110111', 'Feuille Fer Blanc Nu Corps 3 pieces Ø52', ('1', '0.15', '926', '1000', 'body', '52', '73', '76.7', '165.54', 1, None)),
    ('FP-65-29', 'SH-B65', 'D01110211', 'Feuille Fer Blanc Nu Corps 3 pieces Ø65', ('1', '0.15', '854', '827', 'body', '65', '29', '65.2', '205.44', 2, None)),
    ('FP-73-106', 'SH-B106', 'D05110311', 'Feuille Fer Blanc Nu Corps 3 pieces Ø73/1/70', ('1', '0.16', '996', '926', 'body', '73', '106', '110.1', '229.97', 1, None)),
    ('FP-73-101', 'SH-B101', 'D04110411', 'Feuille Fer Blanc Nu Corps 3 pieces Ø73/1/70', ('1', '0.16', '952', '926', 'body', '73', '101', '105.1', '229.97', 1, None)),
    ('FP-99-110', 'SH-B99', 'D06110511', 'Feuille Fer Blanc Nu Corps 3 pièces Ø99 mm', ('1', '0.17', '919', '942', 'body', '99', '110', '114.2', '312', 1, None)),
    ('DP-DRD-83', 'SH-D83', 'D04110411', 'Feuille Fer Blanc Nu Corps 2 pieces DRD Ø83', ('1', '0.17', '940', '909.6', 'drd', '83', '37', None, None, None, '150')),
    ('DP-DRD-65', 'SH-D65', 'D06110511', 'Feuille Fer Blanc Nu Corps 2 pieces DRD Ø65', ('1', '0.17', '832', '705.6', 'drd', '65', '28.5', None, None, None, '116')),
    ('DP-END-99', 'SH-E99-CR', 'D02110111', 'Feuille Fer ECCS Nu Couvercle END Ø99 (401)', ('2', '0.2', '828', '935', 'end', '99', None, None, None, None, '115.5')),
    ('DP-END-65', 'SH-E65-CR', 'D02110111', 'Feuille Fer ECCS Nu Couvercle END Ø65 (211)', ('2', '0.2', '935', '981.2', 'end', '65', None, None, None, None, '80.6')),
    ('DP-END-52', 'SH-E52-CR', 'D02110111', 'Feuille Fer ECCS Nu Couvercle END Ø52 (202)', ('2', '0.19', '900', '955.4', 'end', '52', None, None, None, None, '67.1')),
    ('DP-END-73', 'SH-E73-CR', 'D02110111', 'Feuille Fer ECCS Nu Couvercle END Ø73 (300)', ('2', '0.19', '870', '899', 'end', '73', None, None, None, None, '88.7')),
    ('DP-EOE-65', 'SH-O65', 'D08112412', 'Feuille Fer ECCS Nu Couvercle EOE Ø65 (211)', ('2', '0.18', '804.801', '997', 'eoe', '65', None, None, None, None, '82')),
    ('DP-EOE-70', 'SH-O70', 'D09112432', 'Feuille Fer ECCS Nu Couvercle END Ø73 (214)', ('2', '0.18', '855.517', '1060', 'eoe', '70', None, None, None, None, '87.25')),
)

# ref, source, original, conflicting, impact, applied, decision, sheets, products
REGISTER = (
    ('V-39', 'Feuil2 J10, K10', 'DRD sheets coded D04110411, D06110511', 'Body codes', 'Wrong codes', 'Workbook code used as written', 'Client instruction 28/12/2026', ['SH-D83', 'SH-D65'], ['DP-DRD-83', 'DP-DRD-65']),
    ('V-40', 'Feuil2 M10–P10', 'All four END sheets coded D02110111', 'That is the Ø52 body', 'Wrong codes', 'Workbook code used as written', 'Client instruction 28/12/2026', ['SH-E99-CR', 'SH-E65-CR', 'SH-E52-CR', 'SH-E73-CR'], ['DP-END-99', 'DP-END-65', 'DP-END-52', 'DP-END-73']),
    ('V-41', 'Feuil2 R10, S10', 'D08112412, D09112432', 'Flan type, unassigned cut 24, phase 3', 'Invalid codes', 'Workbook code used as written', 'Client instruction 28/12/2026', ['SH-O65', 'SH-O70'], ['DP-EOE-65', 'DP-EOE-70']),
    ('V-42', 'Feuil2 N15', 'Length 82 mm', '981.2 mm', 'Sheet mass 0.114 instead of 1.368 kg', '981.2', 'Workbook corrected 28/12/2026', ['SH-E65-CR'], ['DP-END-65']),
    ('V-43', 'Feuil2 O21', 'Blank Ø68', 'Drawing 202: 67.10', 'At Ø68 only 182 pieces fit, not 210', '67.10', 'Workbook corrected 28/12/2026', ['SH-E52-CR'], ['DP-END-52']),
    ('V-44', 'Feuil2 P13', 't 0.16', 'P7 and dimension code 08: 0.19', 'Mass 0.982 instead of 1.167 kg', '0.19', 'Workbook corrected 28/12/2026', ['SH-E73-CR'], ['DP-END-73']),
    ('V-45', 'Feuil2 R15, S15', 'Length 1039, 1105 (bounding width B)', 'Ws 997, 1060', 'Area and mass about 4 % high', 'Ws (BR-07)', 'Workbook corrected 28/12/2026', ['SH-O65', 'SH-O70'], ['DP-EOE-65', 'DP-EOE-70']),
    ('V-46', 'Feuil2 S6, S7, S11, S13', '0.19×856, named END Ø73 (214)', 'S7 says ×870; values are EOE Ø70, drawing 65006907 at 0.18', 'Material and name', 'Workbook designation as written; dimensions from drawing 65006907. S7, S6 and S13 corrected to 0.18 × 856', 'Client instruction 28/12/2026', ['SH-O70'], ['DP-EOE-70']),
    ('V-47', 'Feuil2 R11', 'EOE Ø65 cites drawing 211', '211 is END Ø65; EOE is 65006905', 'Traceability', 'Workbook designation as written; drawing reference 65006905', 'Client instruction 28/12/2026', ['SH-O65'], ['DP-EOE-65']),
    ('V-48', 'Feuil2 J12, K12', 'DRD heights 37.5, 29', '§4.3: 37.0, 28.5', 'Entry identity', '§4.3 values', 'Workbook corrected 28/12/2026', ['SH-D83', 'SH-D65'], ['DP-DRD-83', 'DP-DRD-65']),
    ('V-49', 'Feuil2 row 5', 'Raw material article codes empty', 'Client 28/12/2026: a company rule exists', 'Codes not checked', 'Designation rule of §6.3 (complete); code optional', '', [], []),
)


def number(value):
    return None if value in (None, "") else Decimal(str(value))


def dimensions(sheet, product):
    """`refdata.models.dimension_set`, frozen for the historical models."""
    scroll = sheet.profile == "scroll"
    disc = product.geometry == "disc"
    cut = product.cut_reference
    part = "body" if cut.ref_type == "1" else {"2": "drd", "3": "end", "4": "eoe"}.get(cut.cut[:1], "")
    return DimensionSet(
        sheet.nature, number(sheet.thickness),
        number(sheet.height if scroll else sheet.width),
        number(sheet.mean_width if scroll else sheet.length),
        part, number(product.diameter),
        number(product.can_height) if part in ("body", "drd") else None,
        None if disc else number(product.welding_height),
        None if disc else number(product.blank_length),
        None if disc else product.cans_per_blank,
        number(product.blank_diameter) if disc else None)


def seeded(values):
    nature, t, width, length, part, diameter, can, hw, bbl, cans, blank = values
    return DimensionSet(nature, number(t), number(width), number(length), part, number(diameter),
                        number(can), number(hw), number(bbl), cans, number(blank))


def load(apps, schema_editor):
    db = schema_editor.connection.alias

    def records(app, name):
        return apps.get_model(app, name).objects.using(db)

    if not records("refdata", "CatalogueVersion").exists():
        return
    Sheet, Product = records("refdata", "Sheet"), records("refdata", "CuttingProduct")
    Entry, Template = records("refdata", "PsfEntry"), records("refdata", "LayoutTemplate")
    AuditLog = records("core", "AuditLog")

    def audit(record, after):
        AuditLog.create(action="migration", entity=record._meta.label,
                        entity_id=str(record.pk), after=after)

    skipped = []
    for product_code, sheet_id, code, designation, values in LINES:
        sheet = Sheet.filter(internal_id=sheet_id, status="active").first()
        product = Product.filter(code=product_code, status="active").first()
        if sheet and product and Entry.filter(sheet=sheet, product=product).exists():
            continue
        template = sheet and product and Template.filter(
            sheet=sheet, product=product, status="active").order_by("-version", "-pk").first()
        fingerprint = seeded(values).fingerprint()
        if not template or dimensions(sheet, product).fingerprint() != fingerprint \
                or Entry.exclude(status="archived").filter(fingerprint=fingerprint).exists():
            skipped.append(f"{code} ({sheet_id})")
            continue
        entry = Entry.create(article_code=code, designation=designation, sheet=sheet,
                             product=product, template=template, origin="drawing",
                             fingerprint=fingerprint, status="active")
        audit(entry, {"article_code": code, "fingerprint": fingerprint})
    if skipped:
        print("\n  Entrées PSF non créées (feuille, produit ou gabarit modifié) : "
              + ", ".join(skipped))

    Register = records("refdata", "RegisterItem")
    for ref, source, original, conflicting, impact, applied, decision, sheets, products in REGISTER:
        if Register.filter(ref=ref).exists():
            continue
        item = Register.create(
            ref=ref, source=source, original=original, conflicting=conflicting, impact=impact,
            applied=applied, decision=decision, status="open" if ref == "V-49" else "resolved")
        item.sheets.set(Sheet.filter(internal_id__in=sheets))
        item.products.set(Product.filter(code__in=products))
        audit(item, {"ref": ref})


class Migration(migrations.Migration):
    dependencies = [("core", "0004_display_mode"), ("refdata", "0005_psf_entries")]
    operations = [migrations.RunPython(load, migrations.RunPython.noop)]
