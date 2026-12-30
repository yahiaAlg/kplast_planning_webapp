"""Formula cards for the job page: how each frozen result was obtained.

Reads a revision's snapshot only (NFR-03). Stored results are shown as they are; what is derived
here (mass shares, the four margins of a flan sheet) is for display and is never saved."""
from __future__ import annotations

import re
from decimal import ROUND_DOWN, ROUND_HALF_UP, Decimal
from typing import Any, Mapping

from cutting.reports import _sheet_label, code_label, coil_figures
from refdata import workbook
from django.utils.translation import gettext as _

from refdata import lists
from engine import psf
from engine.balance import STAGGERED, STEEL_DENSITY, split_shares
from engine.numbers import PI, SQRT3
from refdata.models import Strategy

D = Decimal
Card = dict[str, Any]


def num(value: Any, places: int = 3) -> str:
    """French figure: thin spaces for thousands, decimal comma, no trailing zeros."""
    rounded = D(str(value)).quantize(D(1).scaleb(-places), ROUND_HALF_UP)
    text = f"{rounded:,f}"
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return text.replace(",", "\u202f").replace(".", ",")


class _Plan:
    def __init__(self, snapshot: Mapping[str, Any]) -> None:
        self.snapshot = snapshot
        self.plan = snapshot["plan"]
        self.geometry = self.plan["geometry"]
        self.result = self.plan["result"]
        self.areas = {k: D(v) for k, v in self.plan["area_mm2"].items()}
        self.refs = snapshot["references"]
        self.thickness = D(self.refs["sheet"]["thickness"])
        self.flans = self.geometry["geometry"] == "rectangle"
        self.count = int(self.result["pieces_per_sheet"])
        self.sheets = self.result.get("sheets")
        self.dims = {d["id"]: D(d["value"]) for d in self.geometry["dimensions"]}

    def kg(self, area: Decimal) -> Decimal:
        """Mass of that area on one sheet."""
        return area * self.thickness * STEEL_DENSITY * D("1e-9")

    def pct(self, area: Decimal) -> str:
        return num(area * 100 / self.areas["sheet"], 2) + " %"

    def shares(self, parts: list[tuple[str, str, Decimal]]) -> Card:
        """Table of (colour key, name, area): surface, share, mass per sheet and per order."""
        head = [_("Zone"), "mm²", "%", _("kg / feuille")]
        if self.sheets:
            head.append(_("kg / commande"))
        rows = []
        for key, name, area in parts:
            cells = [name, num(area, 0), self.pct(area), num(self.kg(area), 4)]
            if self.sheets:
                cells.append(num(self.kg(area) * self.sheets, 1))
            rows.append({"swatch": key, "cells": cells})
        return {"head": head, "rows": rows}

    def mass_formula(self, area: Decimal, label: str) -> list[str]:
        return [label, "A × t × 7 850 × 10⁻⁹",
                f"{num(area, 0)} × {num(self.thickness)} × 7 850 × 10⁻⁹",
                f"{num(self.kg(area), 4)} kg"]

    def margins(self) -> list[dict[str, Any]]:
        """The four waste bands of a flan sheet: full-height sides, then top and bottom."""
        if not self.flans:
            return []
        width, length = self.dims["SW"], self.dims["SL"]
        hw, bbl = self.dims["Hw"], self.dims["BBL"]
        t1, t2 = self.dims["T1"], self.dims["T2"]
        used_w = hw * int(self.result["n"])
        left, bottom_y = width - t1 - used_w, t2 + bbl * int(self.result["m"])
        bands = [("T1", _("Bande droite"), width - t1, D(0), t1, length, t1),
                 ("T1_rest", _("Bande gauche"), D(0), D(0), left, length, left),
                 ("T2", _("Bande haute"), left, D(0), used_w, t2, t2),
                 ("T2_rest", _("Bande basse"), left, bottom_y, used_w, length - bottom_y,
                  length - bottom_y)]
        found = []
        for key, name, x, y, w, h, size in bands:
            if w <= 0 or h <= 0:
                continue
            area = w * h
            found.append({
                "id": key, "name": name, "box": [float(v) for v in (x, y, w, h)],
                "size": num(size), "area": area, "calc": f"{num(w)} × {num(h)}",
                "text": f"{num(size)} mm · {num(area, 0)} mm² · {num(self.kg(area) * 1000, 2)} g "
                        + _("par feuille")})
        return found


def _sheet(p: _Plan) -> Card:
    sheet = p.refs["sheet"]
    if sheet["profile"] == "scroll":
        a, b, formula, dims = sheet["mean_width"], sheet["height"], "Ws × H", ["Ws", "H"]
    else:
        a, b, formula = sheet["width"], sheet["length"], "SW × SL"
        dims = ["SW", "SL"] if p.flans else ["L", "W"]
    area = p.areas["sheet"]
    return {"title": _("Feuille"), "paint": "sheet", "dims": dims,
            "summary": f"{formula} = {num(a)} × {num(b)} = {num(area, 0)} mm²",
            "steps": [[_("Surface"), formula, f"{num(a)} × {num(b)}", f"{num(area, 0)} mm²"],
                      p.mass_formula(area, _("Masse d’une feuille"))],
            "note": _("Nuance %(grade)s, épaisseur %(t)s mm, acier à 7 850 kg/m³.")
            % {"grade": sheet["grade"], "t": num(p.thickness)}}


def _product(p: _Plan) -> Card:
    if p.flans:
        hw, bbl = p.dims["Hw"], p.dims["BBL"]
        one, formula, calc = hw * bbl, "Hw × BBL", f"{num(hw)} × {num(bbl)}"
        dims = ["Hw", "BBL"]
    else:
        d = p.dims["D"]
        one, formula, calc = PI * d * d / 4, "π × D² / 4", f"π × {num(d)}² / 4"
        dims = ["D"]
    steps = [[_("Surface d’une pièce"), formula, calc, f"{num(one, 2)} mm²"],
             [_("Masse d’une pièce"), "a × t × 7 850 × 10⁻⁹",
              f"{num(one, 2)} × {num(p.thickness)} × 7 850 × 10⁻⁹", f"{num(p.kg(one) * 1000, 2)} g"],
             [_("Surface de produit"), "N × a", f"{p.count} × {num(one, 2)}",
              f"{num(p.areas['product'], 0)} mm²"]]
    note = ""
    overlap = p.geometry["info"].get("overlap")
    if overlap is not None:
        note = _("Recouvrement de soudure O = BBL − π × (Ds + t) = %(o)s mm (trait violet, "
                 "indicatif : il n’est pas ajouté à BBL).") % {"o": num(overlap)}
    return {"title": _("Produit"), "paint": "blanks", "dims": dims, "steps": steps, "note": note,
            "summary": f"{formula} = {calc} = {num(one, 2)} mm²"}


def _pieces(p: _Plan) -> Card:
    g, info = p.geometry, p.geometry["info"]
    card: Card = {"title": _("Pièces par feuille"), "paint": "grid", "note": ""}
    if p.flans:
        n, m = int(p.result["n"]), int(p.result["m"])
        steps = []
        for found, label, symbol, total, piece, trim, size_name, trim_name in (
                (n, _("En largeur"), "n", p.dims["SW"], p.dims["Hw"], p.dims["T1"], "Hw", "T1"),
                (m, _("En hauteur"), "m", p.dims["SL"], p.dims["BBL"], p.dims["T2"], "BBL", "T2")):
            sheet_name = "SW" if symbol == "n" else "SL"
            ratio = (total - 2 * trim) / piece
            shown = ratio.quantize(D("0.001"), ROUND_DOWN)
            fits = int((ratio + D("0.001") / piece).to_integral_value(rounding="ROUND_FLOOR"))
            result = f"{found} " + _("flans")
            if fits != found:
                result += " " + _("(fixé par le gabarit)")
            steps.append([label, f"{symbol} = ⌊({sheet_name} − 2 × {trim_name}) / {size_name}⌋",
                          f"⌊({num(total)} − 2 × {num(trim)}) / {num(piece)}⌋ = ⌊{num(shown)}⌋",
                          result])
        steps.append([_("Total"), "N = n × m", f"{n} × {m}", f"{n * m} " + _("flans")])
        card.update(steps=steps, dims=["Hw", "BBL", "T1", "T2"],
                    summary=_("%(n)s en largeur × %(m)s en hauteur = %(t)s") % {
                        "n": n, "m": m, "t": p.count})
        return card
    per_row: dict[int, int] = {}
    for disc in g["discs"]:
        per_row[disc["i"]] = per_row.get(disc["i"], 0) + 1
    px, py = D(info["pitch_x"]), D(info["pitch_y"])
    d, web = p.dims["D"], p.dims["g"]
    steps = [[_("Pas horizontal"), "px = D + g", f"{num(d)} + {num(web)}", f"{num(px)} mm"]]
    if g["strategy"] in STAGGERED:
        steps.append([_("Pas vertical"), "py = px × √3 / 2", f"{num(px)} × 0,866", f"{num(py)} mm"])
    sizes = sorted(set(per_row.values()), reverse=True)
    breakdown = " + ".join(f"{sum(v == s for v in per_row.values())} × {s}" for s in sizes)
    steps += [[_("Rangées"), "", "", str(len(per_row))],
              [_("Disques par rangée"), "", "", " / ".join(map(str, sizes))],
              [_("Total"), _("rangées × disques"), breakdown, f"{p.count} " + _("disques")]]
    card.update(steps=steps, dims=["D", "px", "py"],
                summary=f"{breakdown} = {p.count}")
    if info.get("orientation") == "turned":
        card["note"] = _("Disposition tournée : les rangées suivent la hauteur du dessin.")
    return card


def _quantities(p: _Plan) -> dict[str, Card]:
    inputs, result = p.snapshot["inputs"], p.result
    quantity, reject = D(str(inputs["quantity"])), D(inputs["reject_allowance"])
    per_blank = 1
    if inputs["unit"] == "cans":
        per_blank = int(p.refs["product"].get("cans_per_blank") or 1)
    per_sheet, needed = p.count * per_blank, quantity * (1 + reject)
    sheets, surplus = p.sheets, result["surplus"]
    unit = _("boîtes") if inputs["unit"] == "cans" else _("pièces")
    exact = needed / per_sheet
    need = [_("Besoin avec rebut"), "Q × (1 + r)", f"{num(quantity, 0)} × (1 + {num(reject, 4)})",
            f"{num(needed, 0)} {unit}"]
    count = [_("Feuilles"), "⌈Q × (1 + r) / (N × u)⌉",
             f"⌈{num(needed, 0)} / ({p.count} × {per_blank})⌉ = ⌈{num(exact, 3)}⌉", num(sheets, 0)]
    rest = [_("Excédent"), "F × N × u − Q",
            f"{num(sheets, 0)} × {per_sheet} − {num(quantity, 0)}", f"{num(surplus, 0)} {unit}"]
    cards: dict[str, Card] = {
        "quantity": {"title": _("Quantité"), "steps": [need, count],
                     "summary": f"{need[2]} = {need[3]}",
                     "note": _("Rebut prévu : %(r)s %%.") % {"r": num(reject * 100, 2)}},
        "sheets": {"title": _("Feuilles requises"), "steps": [need, count],
                   "summary": f"{count[2]} = {count[3]}", "note": _("Arrondi à la feuille entière supérieure.")},
        "surplus": {"title": _("Excédent"), "steps": [count, rest], "summary": f"{rest[2]} = {rest[3]}",
                    "note": _("L’excédent compare à la quantité commandée : il contient la marge de rebut.")},
    }
    mass = D(result["mass_kg"])
    parts = [("used", _("Produit"), p.areas["product"]),
             ("waste", _("Non utilisé"), p.areas["sheet"] - p.areas["product"])]
    cards["mass"] = {
        "title": _("Masse"), "paint": "usage", "table": p.shares(parts),
        "steps": [p.mass_formula(p.areas["sheet"], _("Une feuille")),
                  [_("La commande"), "F × masse d’une feuille",
                   f"{num(sheets, 0)} × {num(p.kg(p.areas['sheet']), 5)}", f"{num(mass, 3)} kg"]],
        "summary": f"{num(sheets, 0)} × {num(p.kg(p.areas['sheet']), 5)} kg = {num(mass, 3)} kg"}
    return cards


def _areas(p: _Plan) -> dict[str, Card]:
    total, used = p.areas["sheet"], p.areas["product"]
    unused = total - used
    pct = p.result["utilization_pct"]
    cards: dict[str, Card] = {
        "utilization": {
            "title": _("Utilisation"), "paint": "usage",
            "summary": f"{num(used, 0)} / {num(total, 0)} = {num(pct, 2)} %",
            "steps": [[_("Utilisation"), _("produit / feuille × 100"),
                       f"{num(used, 0)} / {num(total, 0)} × 100", f"{num(pct, 2)} %"],
                      [_("Non utilisé"), _("feuille − produit"),
                       f"{num(total, 0)} − {num(used, 0)}", f"{num(unused, 0)} mm²"]],
            "table": p.shares([("used", _("Utilisé"), used), ("waste", _("Non utilisé"), unused)]),
            "note": _("La réserve de soudure fait partie du produit : elle compte comme utilisée.")
            if p.flans else ""}}
    if p.flans:
        hw, band = p.dims["Hw"], D(str(p.refs["product"].get("reserve_band") or "2.5"))
        weld = p.areas["welding_reserved"]
        zone = p.geometry["zones"][0]
        cards["welding"] = {
            "title": _("Réserve de soudure"), "paint": "welding", "dims": ["Hw"],
            "summary": f"{p.count} × 2 × {num(band)} × {num(hw)} = {num(weld, 0)} mm²",
            "steps": [[_("Surface"), "N × 2 × b × Hw",
                       f"{p.count} × 2 × {num(band)} × {num(hw)}", f"{num(weld, 0)} mm²"],
                      [_("Part du produit"), "soudure / produit × 100",
                       f"{num(weld, 0)} / {num(used, 0)} × 100", f"{num(weld * 100 / used, 2)} %"],
                      p.mass_formula(weld, _("Masse par feuille"))],
            "table": p.shares([("weld", _("Réserve de soudure"), weld),
                               ("used", _("Reste du produit"), used - weld)]),
            "zoom": {"label": _("Zoomer sur une bande"),
                     "box": [float(zone[k]) for k in ("x", "y", "w", "h")]},
            "note": _("Bande sans vernis de %(b)s mm à chaque extrémité de BBL. "
                      "Ce n’est pas une chute.") % {"b": num(band)}}
        margins = p.margins()
        table = p.shares([("waste", m["name"], m["area"]) for m in margins])
        for row, margin in zip(table["rows"], margins):
            row["zoom"], row["dim"] = margin["box"], margin["id"]
            row["cells"][0] += f" : {margin['calc']} mm"
        cards["trim"] = {
            "title": _("Chutes"), "paint": "waste", "dims": [m["id"] for m in margins],
            "summary": f"{num(total, 0)} − {num(used, 0)} = {num(p.areas['trim'], 0)} mm²",
            "steps": [[_("Surface"), _("feuille − produit"), f"{num(total, 0)} − {num(used, 0)}",
                       f"{num(p.areas['trim'], 0)} mm²"],
                      p.mass_formula(p.areas["trim"], _("Masse par feuille"))],
            "table": table,
            "note": _("Choisissez une ligne du tableau pour zoomer sur la bande.")}
        return cards
    d, px = p.dims["D"], D(p.geometry["info"]["pitch_x"])
    staggered = p.geometry["strategy"] in STAGGERED
    cell, disc = (SQRT3 / 2 * px * px if staggered else px * px), PI * d * d / 4
    skeleton, edge = p.areas["skeleton"], p.areas["edge_trim"]
    both = [("skeleton", _("Squelette"), skeleton), ("waste", _("Chute de rive"), edge)]
    cards["skeleton"] = {
        "title": _("Squelette"), "paint": "skeleton", "dims": ["g", "px"],
        "summary": f"{p.count} × ({num(cell, 2)} − {num(disc, 2)}) = {num(skeleton, 0)} mm²",
        "steps": [[_("Cellule d’un disque"), "px² × √3 / 2" if staggered else "px²",
                   f"{num(px)}² × 0,866" if staggered else f"{num(px)}²", f"{num(cell, 2)} mm²"],
                  [_("Squelette"), "N × (cellule − disque)",
                   f"{p.count} × ({num(cell, 2)} − {num(disc, 2)})", f"{num(skeleton, 0)} mm²"],
                  p.mass_formula(skeleton, _("Masse par feuille"))],
        "table": p.shares(both), "note": _("Acier restant entre les disques après découpe.")}
    cards["edge_trim"] = {
        "title": _("Chute de rive"), "paint": "edge", "dims": ["ms", "mt"],
        "summary": f"{num(unused, 0)} − {num(skeleton, 0)} = {num(edge, 0)} mm²",
        "steps": [[_("Surface"), "(feuille − produit) − squelette",
                   f"{num(unused, 0)} − {num(skeleton, 0)}", f"{num(edge, 0)} mm²"],
                  p.mass_formula(edge, _("Masse par feuille"))],
        "table": p.shares(both), "note": _("Perte sur les bords de la feuille.")}
    return cards


def _cuts(p: _Plan) -> dict[str, Card]:
    execution = psf.EXECUTION_BY_STRATEGY[p.geometry["strategy"]]
    name = psf.EXECUTIONS[execution]
    note = (_("Les lignes de coupe sont droites et traversent la feuille.") if execution == "1"
            else _("Les rangées sont décalées d’un demi-pas : plus de disques par feuille."))
    card: Card = {"title": _("Disposition"), "paint": "cuts", "summary": name, "steps": [], "note": note}
    if p.flans:
        n, m = int(p.result["n"]), int(p.result["m"])
        card["steps"] = [
            [_("1re coupe (bandes)"), "n + 1", f"{n} + 1", f"{n + 1} " + _("couteaux")],
            [_("2e coupe (flans)"), "m + 1", f"{m} + 1", f"{m + 1} " + _("couteaux")],
            [_("Total"), "(n + 1) + (m + 1)", f"{n + 1} + {m + 1}", str(p.result["cutters"])]]
        card["summary"] = f"({n} + 1) + ({m} + 1) = {p.result['cutters']} " + _("couteaux")
    return {"layout": card, "execution": {**card, "title": _("Exécution")}}


def _records(p: _Plan) -> dict[str, Card]:
    refs, code = p.refs, p.snapshot["psf_code"]
    template, drawing = refs.get("template") or {}, refs.get("drawing") or {}
    register = sorted(w["register"] for w in p.plan["warnings"] if w.get("register"))
    validated = p.plan["data_status"] != "computed"
    status: Card = {
        "title": _("Statut des données"), "steps": [],
        "summary": _("Validé sur plan") if validated else _("Calculé : essai requis"),
        "table": {"head": [_("Élément"), _("Valeur")], "rows": [{"cells": c} for c in (
            [_("Plan source"), drawing.get("number") or "—"],
            [_("Révision"), template.get("revision") or drawing.get("revision") or "—"],
            [_("Points à valider"), ", ".join(register) or "—"],
            [_("Moteur de calcul"), p.plan["engine_version"]])]},
        "note": _("Le calepinage reproduit celui d’un plan.") if validated
        else _("Calepinage calculé par le moteur, sans plan de référence.")}
    psf_card: Card = {"title": _("Code PSF"), "steps": [], "summary": code or _("Aucun code"),
                      "note": p.snapshot.get("designation") or ""}
    if len(code) == 9:
        dimension = (refs.get("dimension_code") or {}).get("label") or ""
        cut = (refs.get("cut_reference") or {}).get("label") or ""
        psf_card["table"] = {"head": [_("Segment"), _("Valeur"), _("Sens")], "rows": [
            {"cells": c} for c in (
                [_("Famille"), code[0], _("Découpe")], [_("Dimension"), code[1:3], dimension],
                [_("Nature"), code[3], lists.psf_natures().get(code[3], "")],
                [_("Type"), code[4], psf.REF_TYPES.get(code[4], "")],
                [_("Coupe"), code[5:7], cut], [_("Phase"), code[7], _("Découpe")],
                [_("Exécution"), code[8], psf.EXECUTIONS.get(code[8], "")])]}
    return {"psf": psf_card, "status": status}


def _coil(p: _Plan, coil: Mapping[str, Any]) -> dict[str, Card]:
    one, order = coil["sheet"], coil["order"]
    width, length, t = num(coil["coil_width"]), num(coil["length"]), num(coil["thickness"])
    kg = {key: num(one[key], 3) for key in one}
    steps = [[_("Bobine, par feuille"), "W × L × t × 7 850 × 10⁻⁹",
              f"{width} × {length} × {t} × 7 850 × 10⁻⁹", f"{kg['coil_kg']} kg"],
             p.mass_formula(p.areas["sheet"], _("Une feuille")),
             [_("Chute de marges, par feuille"), _("bobine − feuille"),
              f"{kg['coil_kg']} − {kg['sheet_kg']}", f"{kg['scrap_kg']} kg"]]
    if order:
        sheets = num(coil["sheets"], 0)
        steps += [[name, f"F × {_('par feuille')}", f"{sheets} × {kg[key]}",
                   f"{num(order[key], 3)} kg"] for name, key in (
                       (_("La commande : bobine"), "coil_kg"),
                       (_("La commande : chute de marges"), "scrap_kg"))]
    used = order or one
    note = _("Hors bilan de surface : les marges sont coupées avant la mise en feuilles.")
    return {key: {"title": title, "steps": steps, "note": note,
                  "summary": f"{num(used[mass], 3)} kg"}
            for key, title, mass in (("coil", _("Acier de bobine"), "coil_kg"),
                                     ("margin_scrap", _("Chute de marges"), "scrap_kg"))}


def explain(snapshot: Mapping[str, Any]) -> dict[str, Any]:
    """{"facts": rows of the results panel, "cards": their explanations, "plan": canvas data}."""
    p = _Plan(snapshot)
    cards: dict[str, Card] = {"sheet": _sheet(p), "product": _product(p), "pieces": _pieces(p),
                              **_cuts(p), **_records(p), **_areas(p)}
    if p.sheets:
        cards.update(_quantities(p))
    refs, result = p.refs, p.result
    quantity = num(snapshot["inputs"]["quantity"], 0)
    unit = _("boîtes") if snapshot["inputs"]["unit"] == "cans" else (_("flans") if p.flans else _("disques"))

    def area(key: str) -> str:
        return f"{num(p.areas[key], 0)} mm² ({p.pct(p.areas[key])})"

    rows: list[tuple[str, str, str, str]] = [
        ("sheet", "bx-layer", _("Feuille"), _sheet_label(refs["sheet"])),
        ("product", "bx-box", _("Produit"), workbook.product_label(
            refs["product"]["code"], snapshot["psf_code"], snapshot["designation"])),
        ("execution", "bx-cut", _("Exécution"), psf.EXECUTIONS[psf.EXECUTION_BY_STRATEGY[p.geometry["strategy"]]]),
        ("layout", "bx-grid-vertical", _("Disposition"), str(Strategy(p.geometry["strategy"]).label)),
        ("quantity", "bx-hash", _("Quantité"), f"{quantity} {unit}"),
        ("psf", "bx-barcode", _("Code PSF"), code_label(snapshot)),
        ("pieces", "bx-grid-alt", _("Pièces par feuille"), str(p.count))]
    if p.sheets:
        rows += [("sheets", "bx-copy", _("Feuilles requises"), num(p.sheets, 0)),
                 ("surplus", "bx-plus-circle", _("Excédent"), num(result["surplus"], 0)),
                 ("mass", "bx-dumbbell", _("Masse"), num(result["mass_kg"], 3) + " kg")]
    coil = coil_figures(snapshot)
    if coil:
        cards.update(_coil(p, coil))
        rows += [(key, icon, cards[key]["title"], cards[key]["summary"]) for key, icon in (
            ("coil", "bx-cylinder"), ("margin_scrap", "bx-cut"))]
    rows += [("utilization", "bx-pie-chart-alt-2", _("Utilisation"), num(result["utilization_pct"], 2) + " %"),
             ("status", "bx-check-shield", _("Statut des données"),
              _("Validé sur plan") if p.plan["data_status"] != "computed" else _("Calculé"))]
    if p.flans:
        rows += [("welding", "bx-link", _("dont réserve de soudure"), area("welding_reserved")),
                 ("trim", "bx-trash", _("Chutes"), area("trim"))]
    else:
        rows += [("skeleton", "bx-shape-circle", _("Squelette"), area("skeleton")),
                 ("edge_trim", "bx-trash", _("Chute de rive"), area("edge_trim"))]

    pieces = p.areas["product"] / p.count
    canvas = {
        "margins": [{k: m[k] for k in ("id", "name", "box", "text")} for m in p.margins()],
        "piece": f"{num(pieces, 0)} mm² · {num(p.kg(pieces) * 1000, 2)} g",
        "names": {"welding": cards.get("welding", {}).get("summary", ""),
                  "skeleton": cards.get("skeleton", {}).get("summary", ""),
                  "edge_trim": cards.get("edge_trim", {}).get("summary", "")}}
    return {"facts": [{"key": k, "icon": i, "label": label, "value": v} for k, i, label, v in rows],
            "cards": cards, "plan": canvas}


def simple_table(snapshot: Mapping[str, Any]) -> list[dict[str, str]]:
    """The simplified result table (FS §11.5; TC-68): the workbook's words and row order, the
    soudure values after the flan, then sheets, total mass and utilization. The figures are
    those of the technical results, read from the snapshot; only the per-can length of a
    double flan is derived."""
    p = _Plan(snapshot)
    sheet, product = p.refs["sheet"], p.refs["product"]
    material = p.refs.get("raw_material")  # not in plans frozen before this table
    scroll = sheet["profile"] == "scroll"
    cans = int(product.get("cans_per_blank") or 1) if p.flans else 1
    rows: list[dict[str, str]] = []

    def row(key: str, label: str, value: str, unit: str = "", hint: str = "") -> None:
        rows.append({"key": key, "label": label, "value": value, "unit": unit, "hint": hint})

    if product.get("can_height"):
        row("can_height", _("Hauteur boîte"), num(product["can_height"]), "mm")
    row("thickness", _("Épaisseur"), num(p.thickness), "mm")
    row("width", _("Largeur (feuille)"), num(sheet["height" if scroll else "width"]), "mm")

    mode = sheet.get("margin_mode") or "none"
    percent, left, right = (D(sheet.get(k) or 0) for k in (
        "margin_percent", "margin_left", "margin_right"))
    if mode != "none" and (percent if mode == "percent" else left or right):
        if material:
            row("coil_width", _("Largeur (bobine)"), num(material["width"]), "mm")
        if mode == "percent":
            row("margins", _("Marges latérales"), num(percent), "%")
        else:  # "both" stores the same value on each side
            row("margins", _("Marges latérales"), f"{num(left)} + {num(right)}", "mm")

    row("length", _("Longueur (feuille)"), num(sheet["mean_width" if scroll else "length"]), "mm",
        _("longueur moyenne, sans les dents") if scroll else "")
    row("density", _("Densité d’acier (kg/m³)"), num(STEEL_DENSITY, 0))
    row("area", _("Surface feuille (m²)"), num(p.areas["sheet"] / 1_000_000, 6))
    row("sheet_mass", _("Poids feuille (kg)"), num(p.kg(p.areas["sheet"]), 3))

    if p.flans:
        row("flan_length", _("Dimension flan : Longueur"), num(p.dims["Hw"] / cans), "mm")
        row("flan_width", _("Dimension flan : Largeur"), num(p.dims["BBL"]), "mm")
        for key, field, label in (
                ("band", "reserve_band", _("Largeur de soudure (bande réservée)")),
                ("overlap", "overlap_info", _("Recouvrement de soudure"))):
            if product.get(field):
                row(key, label, num(product[field]), "mm")
    else:
        row("diameter", _("Coupe circulaire : Diamètre"), num(p.dims["D"]), "mm")
    row("count", _("Nbre flan ou coupe / feuille"), num(p.count * cans, 0))

    if p.sheets:
        row("sheets", _("Feuilles requises"), num(p.sheets, 0))
        row("mass", _("Masse totale"), num(p.result["mass_kg"], 3), "kg")
    row("utilization", _("Matière utilisée"), num(p.result["utilization_pct"], 2), "%")
    return rows


def simple_figures(snapshot: Mapping[str, Any]) -> list[dict[str, str]]:
    """The large figures beside the simplified drawing (FS §11.5; TC-76). Net + soudure is the
    utilization, and waste makes 100 %. Soudure is for body flans only; "overlap" is a part of
    it, not a fourth share."""
    p = _Plan(snapshot)
    product = p.refs["product"]
    cans = int(product.get("cans_per_blank") or 1) if p.flans else 1
    overlap = D(str(product.get("overlap_info") or 0)) if p.flans else D(0)
    total = p.areas["sheet"]
    shares = split_shares(
        total, p.areas.get("welding_reserved", D(0)), D(p.result["utilization_pct"]),
        p.count * overlap * p.dims["Hw"] if overlap else D(0))

    def figure(key: str, label: str, value: str, unit: str = "") -> dict[str, str]:
        return {"key": key, "label": label, "value": value, "unit": unit}

    def percent(key: str, label: str) -> dict[str, str]:
        return figure(key, label, f"{shares[key]:.2f}".replace(".", ","), "%")

    rows = [figure("count", _("Pièces par feuille"), num(p.count * cans, 0)),
            percent("net", _("Matière nette"))]
    if p.flans:
        rows.append(percent("soudure", _("Soudure")))
        if overlap:
            rows.append(percent("overlap", _("dont recouvrement")))
    rows += [percent("waste", _("Chute")),
             figure("waste_mass", _("Chute par feuille"),
                    num(p.kg(total - p.areas["product"]), 3), "kg")]
    return rows


SIMPLE_ICONS = {
    "can_height": "bx-ruler", "thickness": "bx-layer", "width": "bx-move-horizontal",
    "coil_width": "bx-cylinder", "margins": "bx-border-outer", "length": "bx-move-vertical",
    "density": "bx-atom", "area": "bx-shape-square", "sheet_mass": "bx-dumbbell",
    "flan_length": "bx-move-horizontal", "flan_width": "bx-move-vertical", "band": "bx-link",
    "overlap": "bx-intersect", "diameter": "bx-circle", "count": "bx-grid-alt",
    "sheets": "bx-copy", "mass": "bx-dumbbell", "utilization": "bx-pie-chart-alt-2"}


def simple_explain(snapshot: Mapping[str, Any]) -> dict[str, Any]:
    """The formula cards of the simplified page: one per row of the table and per large figure.
    The technical cards are reused, with the workbook's words in place of the symbols."""
    p, full = _Plan(snapshot), explain(snapshot)
    base: dict[str, Card] = full["cards"]
    sheet, product = p.refs["sheet"], p.refs["product"]
    cans = int(product.get("cans_per_blank") or 1) if p.flans else 1
    total, used = p.areas["sheet"], p.areas["product"]
    words = {
        "SW": _("largeur feuille"), "SL": _("longueur feuille"),
        "Hw": _("longueur flan double") if cans > 1 else _("longueur flan"),
        "BBL": _("largeur flan"), "T1": _("marge de côté"), "T2": _("marge de tête"),
        "Ws": _("longueur moyenne"), "H": _("largeur feuille"), "D": _("diamètre"),
        "b": _("bande")}
    symbols = re.compile(r"\b(" + "|".join(words) + r")\b")

    def plain(text: str) -> str:
        return symbols.sub(lambda m: words[m[1]], text)

    def reuse(key: str, title: str, **changes: Any) -> Card:
        card = {**base[key], "title": title, **changes}
        card["steps"] = [[plain(s[0]), plain(s[1]), *s[2:]] for s in card.get("steps") or []]
        card["note"] = plain(card.get("note") or "")
        return card

    def card(title: str, summary: str, paint: str, steps: list[list[str]] | None = None,
             note: str = "", dims: list[str] | None = None) -> Card:
        return {"title": title, "summary": summary, "paint": paint, "steps": steps or [],
                "note": note, "dims": dims or []}

    cards: dict[str, Card] = {}
    rows = [{**r, "icon": SIMPLE_ICONS[r["key"]]} for r in simple_table(snapshot)]
    for r in rows:
        key, label, value = r["key"], r["label"], f"{r['value']} {r['unit']}".strip()
        said = f"{label} = {value}"
        if key in ("can_height", "coil_width", "margins"):
            cards[key] = card(label, said, "blanks" if key == "can_height" else "sheet",
                              note=_("Donnée reprise telle quelle, sans calcul."))
        elif key == "thickness":
            cards[key] = card(label, said, "sheet", note=_("Nuance %(grade)s.")
                              % {"grade": sheet["grade"]})
        elif key == "width":
            cards[key] = card(label, said, "sheet", dims=["SW", "H", "W"],
                              note=_("Côté de la feuille montré sur le plan."))
        elif key == "length":
            cards[key] = card(label, said, "sheet", dims=["SL", "Ws", "L"], note=r["hint"])
        elif key == "density":
            cards[key] = card(label, said, "sheet", note=_("Valeur fixe pour l’acier."))
        elif key == "area":
            first = base["sheet"]["steps"][0]
            cards[key] = reuse("sheet", label, summary=said, note="", steps=[
                first, [_("En m²"), "mm² / 1 000 000", f"{num(total, 0)} / 1 000 000", value]])
        elif key == "sheet_mass":
            cards[key] = reuse("sheet", label, summary=said, note="",
                               steps=[p.mass_formula(total, _("Masse d’une feuille"))])
        elif key == "flan_length":
            steps = [[_("Par boîte"), _("flan double / boîtes"),
                      f"{num(p.dims['Hw'])} / {cans}", value]] if cans > 1 else []
            cards[key] = card(label, said, "blanks", steps, dims=["Hw"])
        elif key == "flan_width":
            cards[key] = card(label, said, "blanks", dims=["BBL"])
        elif key == "band":
            cards[key] = reuse("welding", label)
        elif key == "overlap":
            lap = D(str(product["overlap_info"]))
            area = p.count * lap * p.dims["Hw"]
            cards[key] = card(label, said, "welding", [
                [_("Surface"), plain("N × O × Hw"),
                 f"{p.count} × {num(lap)} × {num(p.dims['Hw'])}", f"{num(area, 0)} mm²"],
                p.mass_formula(area, _("Masse par feuille"))],
                _("Le recouvrement est compris dans la bande de soudure."))
        elif key == "diameter":
            cards[key] = reuse("product", label, summary=said)
        elif key == "count":
            extra = {}
            if cans > 1:
                extra = {"summary": f"{p.count} × {cans} = {value}", "steps": [
                    *base["pieces"]["steps"],
                    [_("Par boîte"), _("flans × boîtes"), f"{p.count} × {cans}", value]]}
            cards[key] = reuse("pieces", label, **extra)
        else:  # sheets, mass, utilization
            cards[key] = reuse(key, label)

    figures = simple_figures(snapshot)
    shown = {f["key"]: f"{f['value']} {f['unit']}".strip() for f in figures}
    waste_card = "trim" if p.flans else "utilization"
    for f in figures:
        key, label, value = f["key"], f["label"], shown[f["key"]]
        said = f"{label} = {value}"
        if key == "count":
            found = {**cards["count"], "title": label}
        elif key == "net":
            steps = [[label, _("utilisation − soudure"),
                      f"{num(p.result['utilization_pct'], 2)} % − {shown['soudure']}", value]
                     ] if "soudure" in shown else []
            found = card(label, said, "blanks", steps)
        elif key == "soudure":
            found = reuse("welding", label, summary=said, steps=[
                [label, _("soudure / feuille × 100"),
                 f"{num(p.areas['welding_reserved'], 0)} / {num(total, 0)} × 100", value]])
        elif key == "overlap":
            found = {**cards["overlap"], "title": label, "summary": said}
        elif key == "waste":
            found = reuse(waste_card, label, summary=said, steps=[
                [label, _("(feuille − produit) / feuille × 100"),
                 f"({num(total, 0)} − {num(used, 0)}) / {num(total, 0)} × 100", value]])
        else:  # waste_mass
            found = card(label, said, "waste" if p.flans else "usage",
                         [p.mass_formula(total - used, label)])
        cards["f_" + key] = found

    return {"rows": rows, "cards": cards, "plan": full["plan"],
            "figures": [{**f, "key": "f_" + f["key"], "part": f["key"] == "overlap"}
                        for f in figures]}
