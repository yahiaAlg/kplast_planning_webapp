"""Report figures, all read from a revision's frozen snapshot (NFR-03)."""
from __future__ import annotations

from typing import Any, Mapping
from decimal import Decimal
from engine.material import coil_usage
from engine.numbers import EPS
from refdata import workbook
from cutting.models import CuttingJob, PlanRevision
from typing import TYPE_CHECKING
if TYPE_CHECKING:
    from django_stubs_ext import StrOrPromise
from decimal import ROUND_HALF_UP, Decimal

from django.utils.formats import date_format
from django.utils.timezone import localtime
from django.utils.translation import gettext as _

from refdata.models import Strategy

AREAS = {"sheet": "Feuille", "product": "Produit", "welding_reserved": "dont réserve de soudure",
         "skeleton": "Squelette", "edge_trim": "Chute de rive", "trim": "Chutes"}


def _number(value: object) -> Decimal | None:
    return None if value in (None, "") else Decimal(str(value))


def warning_texts(snapshot: Mapping[str, Any]) -> list[str]:
    return sorted(" ".join(filter(None, (w["code"], w.get("register", ""), w.get("declared"),
                                         w.get("computed"))))
                  for w in snapshot["plan"]["warnings"])


def area_rows(snapshot: Mapping[str, Any]) -> list[dict[str, Any]]:
    areas = snapshot["plan"]["area_mm2"]
    total = Decimal(areas["sheet"])
    return [{"key": key, "label": _(label), "mm2": Decimal(areas[key]),
             "pct": (Decimal(areas[key]) * 100 / total).quantize(Decimal("0.01"), ROUND_HALF_UP)}
            for key, label in AREAS.items() if key in areas]


def _sheet_label(s: dict[str, Any]) -> str:
    scroll = s["profile"] == "scroll"
    return workbook.sheet_label(s["internal_id"], s["nature"], s["thickness"],
                                s["height" if scroll else "width"],
                                s["mean_width" if scroll else "length"])


def coil_figures(snapshot: Any) -> dict[str, Any] | None:
    """Coil steel and margin scrap, per sheet and for the order (FS §6.6, BR-27). None
    without side margins. Outside the sheet area balance."""
    refs = snapshot["references"]
    sheet = refs["sheet"]
    mode = sheet.get("margin_mode") or "none"
    if mode == "none":
        return None
    scroll = sheet["profile"] == "scroll"
    width, length, thickness = (Decimal(sheet[k]) for k in (
        "height" if scroll else "width", "mean_width" if scroll else "length", "thickness"))
    material = refs.get("raw_material")
    if material:
        coil = Decimal(material["width"])
    elif mode == "percent":  # frozen before the article was kept: from the margins
        coil = (width / (1 - Decimal(sheet["margin_percent"]) / 100)).quantize(EPS)
    else:
        coil = width + Decimal(sheet["margin_left"]) + Decimal(sheet["margin_right"])
    if coil == width:
        return None
    sheets = snapshot["plan"]["result"].get("sheets")
    return {"coil_width": coil, "length": length, "thickness": thickness, "sheets": sheets,
            "sheet": coil_usage(1, coil, width, length, thickness),
            "order": coil_usage(int(sheets), coil, width, length, thickness) if sheets else None}


def code_label(snapshot: Any) -> str:
    """The code with the catalogue version it is read in (FS §5.9, §11.1): codes may move."""
    code, version = snapshot["psf_code"], snapshot.get("catalogue_version")
    if not code:
        return "—"
    return _("%(code)s (catalogue v%(version)s)") % {
        "code": code, "version": version} if version else code


def title_block(revision: PlanRevision) -> dict[str, Any]:
    """DS §7.6."""
    snapshot = revision.frozen
    refs = snapshot["references"]
    sheet, drawing = refs["sheet"], refs["drawing"] or {}
    return {
        "code_label": code_label(snapshot),
        "psf_code": (code := snapshot["psf_code"]), "designation": (name := snapshot["designation"]),
        "product": workbook.product_label(refs["product"]["code"], code, name),
        "sheet": _sheet_label(sheet),
        "thickness": sheet["thickness"], "grade": sheet["grade"],
        "drawing": drawing.get("number", ""),
        "drawing_revision": (refs["template"] or {}).get("revision") or drawing.get("revision", ""),
        "scale": _("Sans échelle"), "job": snapshot["job"], "revision": snapshot["rev"],
        "engine_version": snapshot["plan"]["engine_version"],
        "data_status": snapshot["plan"]["data_status"],
        "register_items": sorted(w["register"] for w in snapshot["plan"]["warnings"]
                                 if w.get("register"))}


def summary_rows(revision: PlanRevision) -> list[Any]:
    snapshot = revision.frozen
    plan, inputs, block = snapshot["plan"], snapshot["inputs"], title_block(revision)
    result = plan["result"]
    rows = [
        (_("Travail"), block["job"]), (_("Révision"), block["revision"]),
        (_("Version moteur"), block["engine_version"]),
        (_("Version catalogue"), snapshot["catalogue_version"]),
        (_("Code PSF"), block["psf_code"]), (_("Désignation"), block["designation"]),
        (_("Produit"), block["product"]), (_("Feuille"), block["sheet"]),
        (_("Stratégie"), str(Strategy(inputs["strategy"]).label)),
        (_("Statut des données"), block["data_status"]),
        (_("Quantité demandée"), inputs["quantity"]), (_("Unité"), inputs["unit"]),
        (_("Taux de rebut"), _number(inputs["reject_allowance"])),
        (_("Pièces par feuille"), result["pieces_per_sheet"]),
        (_("Feuilles"), result.get("sheets")), (_("Excédent"), result.get("surplus")),
        (_("Masse (kg)"), _number(result.get("mass_kg"))),
        (_("Rendement (%)"), _number(result["utilization_pct"]))]
    coil = coil_figures(snapshot)
    if coil and coil["order"]:
        rows += [(_("Acier de bobine (kg)"), coil["order"]["coil_kg"]),
                 (_("Chute de marges (kg)"), coil["order"]["scrap_kg"])]
    for area in area_rows(snapshot):
        rows += [(f'{area["label"]} (mm²)', area["mm2"]), (f'{area["label"]} (%)', area["pct"])]
    rows.append((_("Avertissements"), ", ".join(warning_texts(snapshot))))
    unblock = getattr(revision, "count_unblock", None)  # not in the snapshot: decided later
    if unblock:
        rows.append((_("Lancement débloqué"), _("%(reason)s (%(user)s, %(date)s)") % {
            "reason": unblock.reason, "user": unblock.user,
            "date": date_format(localtime(unblock.at), "d/m/Y")}))
    rows.append(("SHA-256", revision.snapshot_sha256))
    return rows


def trail(revision: PlanRevision) -> list[dict[str, Any]]:
    """Inputs → formulas → intermediate values (FS §13)."""
    snapshot = revision.frozen
    plan, inputs = snapshot["plan"], snapshot["inputs"]
    refs, result, areas = snapshot["references"], plan["result"], plan["area_mm2"]
    product, sheet = refs["product"], refs["sheet"]
    dims = {d["id"]: d["value"] for d in plan["geometry"]["dimensions"]}
    count = result["pieces_per_sheet"]
    per_blank = product["cans_per_blank"] if inputs["unit"] == "cans" else 1
    steps = []

    def step(label: StrOrPromise, formula: str, values: object, value: object) -> None:
        steps.append({"label": str(label), "formula": formula, "values": values,
                      "result": str(value)})

    if plan["geometry"]["geometry"] == "disc":
        px, py = result["pitch_x"], result["pitch_y"]
        step(_("Pas horizontal"), "px = D + g",
             f'{product["blank_diameter"]} + {dims["g"]}', px)
        staggered = inputs["strategy"].startswith("STAGGERED")
        step(_("Pas vertical"), "py = √3/2 × px" if staggered else "py = px", px, py)
        step(_("Flans par feuille"), "N = Σ disques", f'{result["columns"]} × {result["rows"]}',
             count)
        step(_("Surface produit"), "N × π × D² / 4",
             f'{count} × π × {product["blank_diameter"]}² / 4', areas["product"])
        step(_("Squelette"), "min(S − produit, N × (cellule − π × D² / 4))", px,
             areas["skeleton"])
        step(_("Chute de rive"), "S − produit − squelette",
             f'{areas["sheet"]} − {areas["product"]} − {areas["skeleton"]}', areas["edge_trim"])
    else:
        step(_("Flans par feuille"), "N = n × m", f'{result["n"]} × {result["m"]}', count)
        step(_("Surface produit"), "N × Hw × BBL",
             f'{count} × {product["welding_height"]} × {product["blank_length"]}',
             areas["product"])
        step(_("Réserve de soudure"), "N × 2 × réserve × Hw",
             f'{count} × 2 × {product["reserve_band"]} × {product["welding_height"]}',
             areas["welding_reserved"])
        step(_("Chutes"), "S − produit", f'{areas["sheet"]} − {areas["product"]}', areas["trim"])
    step(_("Rendement (%)"), "produit / S × 100", f'{areas["product"]} / {areas["sheet"]} × 100',
         result["utilization_pct"])
    if "sheets" in result:
        step(_("Feuilles"), "⌈Q × (1 + r) / (N × u)⌉",
             f'⌈{inputs["quantity"]} × (1 + {inputs["reject_allowance"]}) / '
             f'({count} × {per_blank})⌉', result["sheets"])
        step(_("Excédent"), "feuilles × N × u − Q",
             f'{result["sheets"]} × {count} × {per_blank} − {inputs["quantity"]}',
             result["surplus"])
        step(_("Masse (kg)"), "feuilles × S × t × 7850 × 10⁻⁹",
             f'{result["sheets"]} × {areas["sheet"]} × {sheet["thickness"]} × 7850 × 10⁻⁹',
             result["mass_kg"])
    return steps
