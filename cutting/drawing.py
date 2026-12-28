"""SVG of a frozen plan (DS §7): millimetre viewBox, inlined light colours, hatch patterns.
No area is computed here. `render_svg` is the technical drawing and reads only the plan's
geometry; `render_simple` (FS §11.5) also reads the snapshot's product for the soudure values."""
from __future__ import annotations

from typing import Any, Mapping, Sequence
from decimal import Decimal
from xml.sax.saxutils import escape, quoteattr

from django.utils.translation import gettext as _
from django.utils.translation import gettext_noop

INK, DIM, CUT, SCORE = "#0f172a", "#334155", "#0f172a", "#475569"
RESERVE, OVERLAP, SKELETON, TRIM = "#0891b2", "#7c3aed", "#64748b", "#ea580c"
STAGGERED = ("STAGGERED_SCROLL", "STAGGERED_RECT")
DIMENSION_NAMES = {
    "SW": gettext_noop("Largeur de la feuille"), "SL": gettext_noop("Longueur de la feuille"),
    "Hw": gettext_noop("Hauteur de soudage (largeur d’un flan)"),
    "BBL": gettext_noop("Longueur développée du flan (sens du laminage)"),
    "T1": gettext_noop("Rognure latérale, côté droit"),
    "T1_rest": gettext_noop("Chute latérale restante, côté gauche"),
    "T2": gettext_noop("Rognure de tête, en haut"),
    "T2_rest": gettext_noop("Chute restante, en bas"),
    "D": gettext_noop("Diamètre du disque"), "px": gettext_noop("Pas horizontal entre centres"),
    "py": gettext_noop("Pas vertical entre rangées"),
    "g": gettext_noop("Toile (acier entre deux disques)"), "ms": gettext_noop("Marge latérale"),
    "mt": gettext_noop("Marge de tête"), "Ws": gettext_noop("Largeur moyenne de la feuille"),
    "H": gettext_noop("Hauteur de la feuille"), "B": gettext_noop("Largeur d’encombrement"),
    "d": gettext_noop("Profondeur de l’ondulation"), "L": gettext_noop("Longueur de la feuille"),
    "W": gettext_noop("Largeur de la feuille"),
}


def dimension_legend(plan: Mapping[str, Any]) -> list[dict[str, str]]:
    """One entry per dimension drawn, in the engine's order."""
    return [{"id": d["id"], "code": d["id"].split("_")[0], "value": fr(d["value"]),
             "name": _(DIMENSION_NAMES.get(d["id"], d["id"]))}
            for d in plan["geometry"]["dimensions"] if Decimal(d["value"])]


def fr(value: Any) -> str:
    """Dimension text: up to 3 decimals without trailing zeros, decimal comma."""
    text = f"{Decimal(value):.3f}".rstrip("0").rstrip(".")
    return text.replace(".", ",")


def _n(value: float) -> str:
    return f"{value:.3f}"


def _line(a: Sequence[float], b: Sequence[float], colour: str, width: float = 1, dash: str = "", extra: str = "") -> str:
    dash = f' stroke-dasharray="{dash}"' if dash else ""
    return (f'<line x1="{_n(a[0])}" y1="{_n(a[1])}" x2="{_n(b[0])}" y2="{_n(b[1])}" '
            f'stroke="{colour}" stroke-width="{width}"{dash} '
            f'vector-effect="non-scaling-stroke"{extra}/>')


def _rect(x: float, y: float, w: float, h: float, attrs: str) -> str:
    return f'<rect x="{_n(x)}" y="{_n(y)}" width="{_n(w)}" height="{_n(h)}" {attrs}/>'


def _text(x: float, y: float, value: str, size: float, turn: bool = False, extra: str = "") -> str:
    rotate = f' transform="rotate(-90 {_n(x)} {_n(y)})"' if turn else ""
    return (f'<text x="{_n(x)}" y="{_n(y)}" font-size="{_n(size)}" text-anchor="middle" '
            f'font-family="Inter, sans-serif" fill="{INK}" stroke="#ffffff" '
            f'stroke-width="{_n(size / 4)}" paint-order="stroke"{rotate}{extra}>{escape(value)}</text>')


def _pattern(name: str, colour: str, step: float, cross: bool = False, ground: str = "") -> str:
    lines = _rect(0, 0, step, step, f'fill="{ground}"') if ground else ""
    lines += _line((0, 0), (0, step), colour)
    if cross:
        lines += _line((0, 0), (step, 0), colour)
    return (f'<pattern id="{name}" patternUnits="userSpaceOnUse" width="{_n(step)}" '
            f'height="{_n(step)}" patternTransform="rotate(45)">{lines}</pattern>')


def _cell(x: float, y: float, pitch: float, hexagon: bool) -> str:
    """Area a disc owns: its skeleton is this cell minus the disc (as in the area balance)."""
    half = pitch / 2
    if not hexagon:
        return _rect(x - half, y - half, pitch, pitch, 'fill="url(#skeleton)"')
    side = pitch / 3 ** 0.5
    points = ((x, y - side), (x + half, y - side / 2), (x + half, y + side / 2),
              (x, y + side), (x - half, y + side / 2), (x - half, y - side / 2))
    return (f'<polygon points="{" ".join(f"{_n(a)},{_n(b)}" for a, b in points)}" '
            f'fill="url(#skeleton)"/>')


def _group(parts: list[str], start: int, name: str) -> None:
    """Wrap one dimension's lines and label so the page can point at it."""
    parts[start:] = [f'<g class="dim" data-dim={quoteattr(name)}>{"".join(parts[start:])}</g>']


def _dimensions(dimensions: list[dict[str, Any]], width: float, height: float, size: float) -> list[str]:
    """Chains outside the sheet, shortest innermost; "inside" ones stay in place.
    A value too short to carry its label goes to a note under the sheet."""
    tiers: dict[str, int] = {}
    parts: list[str] = []
    notes: list[str] = []
    gap = size * 2
    for item in sorted(dimensions, key=lambda d: Decimal(d["value"])):
        if not Decimal(item["value"]):
            continue
        side = item["side"]
        a, b = [[float(v) for v in item[key]] for key in ("from", "to")]
        start = len(parts)
        if side != "inside":
            tiers[side] = tiers.get(side, 0) + 1
            offset = tiers[side] * gap
            axis, at = {"top": (1, -offset), "bottom": (1, height + offset),
                        "left": (0, -offset), "right": (0, width + offset)}[side]
            ends = []
            for point in (a, b):
                moved = list(point)
                moved[axis] = at
                parts.append(_line(point, moved, DIM, 0.5))
                ends.append(moved)
            a, b = ends
        parts.append(_line(a, b, DIM, 1, extra=' marker-start="url(#arrow)" '
                                               'marker-end="url(#arrow)"'))
        parts.append(_line(a, b, "transparent", 14, extra=' class="hit"'))
        label = item.get("label") or f'{item["id"].split("_")[0]} {fr(item["value"])}'
        if side == "inside" and float(item["value"]) < size * 4:
            notes.append(label)
            _group(parts, start, item["id"])
            continue
        turn = abs(b[1] - a[1]) > abs(b[0] - a[0])
        x, y = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
        x, y = (x - size / 3, y) if turn else (x, y - size / 3)
        along = sorted((a[1], b[1]) if turn else (a[0], b[0]))
        parts.append(_text(x, y, label, size, turn,
                           f' data-lift="{_n(size / 3)}" data-span="{_n(along[0])} {_n(along[1])}"'))
        _group(parts, start, item["id"])
    if notes:
        below = height + (tiers.get("bottom", 0) + 1) * gap
        parts.append(_text(width / 2, below, " · ".join(notes), size))
    return parts


def _points(outline: Sequence[Sequence[Any]]) -> str:
    return " ".join(f"{float(x):.3f},{float(y):.3f}" for x, y in outline)


def _blank_fill(grey: bool) -> str:
    return "#e6e6e6" if grey else "#d8e9e8"


def _blank(grey: bool) -> str:
    return (f'fill="{_blank_fill(grey)}" stroke="#0f766e" stroke-width="1" '
            'vector-effect="non-scaling-stroke" class="blank"')


def _document(layers: Mapping[str, list[str]], title: str, summary: str, width: float,
              height: float, margin: float, size: float, outline: str, patterns: str,
              below: float = 0) -> str:
    head = size * 0.6
    body = "".join(
        f'<g id="layer-{name}"'
        + (' clip-path="url(#sheet-clip)"' if name == "skeleton" else "")
        + f'>{"".join(parts)}</g>' for name, parts in layers.items())
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" role="img" aria-label={quoteattr(summary)} '
        f'viewBox="{_n(-margin)} {_n(-margin)} {_n(width + 2 * margin)} '
        f'{_n(height + 2 * margin + below)}" preserveAspectRatio="xMidYMid meet">'
        f'<title>{escape(title)}</title><desc>{escape(summary)}</desc><defs>{patterns}'
        f'<marker id="arrow" viewBox="0 0 10 10" refX="10" refY="5" markerWidth="{_n(head)}" '
        f'markerHeight="{_n(head)}" markerUnits="userSpaceOnUse" orient="auto-start-reverse">'
        f'<path d="M0 2L10 5L0 8z" fill="{DIM}"/></marker>'
        f'<clipPath id="sheet-clip"><polygon points="{outline}"/></clipPath></defs>{body}</svg>')


def render_svg(plan: Mapping[str, Any], title: str, grey: bool = False) -> str:
    """`grey` is the print variant: blanks in 10 % grey."""
    geometry = plan["geometry"]
    width, height = (float(v) for v in geometry["bbox"])
    size = max(width, height) / 60
    flans = geometry["geometry"] == "rectangle"
    blank = _blank(grey)
    outline = _points(geometry["outline"])

    layers: dict[str, list[str]] = {name: [] for name in ("sheet", "trim", "skeleton", "blanks", "reserved",
                                    "lines", "cuts", "outline", "dimensions", "labels")}
    layers["sheet"].append(f'<polygon points="{outline}" fill="#ffffff"/>')
    layers["trim"].append(f'<polygon points="{outline}" fill="url(#trim)"/>')
    for disc in geometry["discs"]:
        x, y, d = (float(disc[k]) for k in ("x", "y", "d"))
        pitch = float(geometry["info"]["pitch_x"])
        layers["skeleton"].append(_cell(x, y, pitch, geometry["strategy"] in STAGGERED))
        circle = f'cx="{_n(x)}" cy="{_n(y)}" r="{_n(d / 2)}"'
        layers["blanks"].append(
            f'<circle {circle} fill="#ffffff"/>'
            f'<circle {circle} {blank} data-i="{disc["i"]}" data-k="{disc["k"]}"/>')
    for flan in geometry["flans"]:
        x, y, w, h = (float(flan[k]) for k in ("x", "y", "w", "h"))
        layers["blanks"].append(
            _rect(x, y, w, h, 'fill="#ffffff"')
            + _rect(x, y, w, h, f'{blank} data-i="{flan["n"]}" data-k="{flan["m"]}"'))
        layers["labels"].append(_text(x + w / 2, y + h / 2, f'{flan["n"]}.{flan["m"]}', size))
    for zone in geometry["zones"]:
        box = [float(zone[k]) for k in ("x", "y", "w", "h")]
        layers["reserved"].append(_rect(*box, f'fill="url(#reserve)" stroke="{RESERVE}" '  # type: ignore[arg-type, call-arg, misc]
                                        'stroke-dasharray="2 3" '
                                        'vector-effect="non-scaling-stroke"'))
    styles = {"overlap": ("lines", OVERLAP, 2.6, ""), "score": ("lines", SCORE, 1, "8 3 2 3"),
              "strip": ("cuts", CUT, 1, "7 4"), "cross": ("cuts", CUT, 1, "7 4")}
    for line in geometry["cut_lines"]:
        layer, colour, stroke, dash = styles[line["kind"]]
        a, b = [[float(v) for v in line[key]] for key in ("from", "to")]
        layers[layer].append(_line(a, b, colour, stroke, dash))
    layers["outline"].append(f'<polygon points="{outline}" fill="none" stroke="{INK}" '
                             'stroke-width="2.2" vector-effect="non-scaling-stroke"/>')
    if not flans:  # bounding rectangle of the scroll outline
        layers["outline"].append(_rect(0, 0, width, height,
                                       f'fill="none" stroke="{SKELETON}" stroke-dasharray="6 5" '
                                       'vector-effect="non-scaling-stroke"'))
    layers["dimensions"] = _dimensions(geometry["dimensions"], width, height, size)

    margin = size * 2 * (max(2, sum(d["side"] == "top" for d in geometry["dimensions"])) + 2)
    summary = _("%(count)s pièces sur une feuille de %(width)s × %(height)s mm") % {
        "count": geometry["count"], "width": fr(geometry["bbox"][0]),
        "height": fr(geometry["bbox"][1])}
    patterns = (f'{_pattern("trim", TRIM, size * 0.6, cross=True)}'
                f'{_pattern("skeleton", SKELETON, size * 0.2, ground="#ffffff")}'
                f'{_pattern("reserve", RESERVE, size * 0.25)}')
    return _document(layers, title, summary, width, height, margin, size, outline, patterns)


def _overlap_detail(flan: Mapping[str, Any], band: Decimal, overlap: Decimal, height: float,
                    width: float, size: float, blank_fill: str) -> list[str]:
    """One end of a piece, enlarged: the reserved band and the overlap inside it, measured
    from the edge. "A" marks the end it shows on the sheet."""
    x, y, w = (float(flan[k]) for k in ("x", "y", "w"))
    mark = (x + w / 4, y + float(band) / 2)
    deep = size * 8  # drawn height of the band
    lap = deep * float(overlap / band)
    wide, top = size * 24, height + size * 10
    left = width / 2 - wide / 2
    right, bottom = left + wide, top + deep + size * 2
    parts = [f'<circle cx="{_n(mark[0])}" cy="{_n(mark[1])}" r="{_n(size)}" fill="none" '
             f'stroke="{INK}" stroke-width="1.5" vector-effect="non-scaling-stroke"/>',
             _text(mark[0], mark[1] + size * 2.2, "A", size),
             _text(width / 2, top - size, _("Détail A (agrandi) : un bout du flan"), size),
             _rect(left, top, wide, bottom - top, f'fill="{blank_fill}"'),
             _rect(left, top, wide, deep, f'fill="{RESERVE}" fill-opacity="0.35"'),
             _rect(left, top, wide, lap, f'fill="url(#overlap)" stroke="{OVERLAP}" '
                                         'vector-effect="non-scaling-stroke"')]
    for a, b in (((left, bottom), (left, top)), ((left, top), (right, top)),
                 ((right, top), (right, bottom))):  # open below: the piece goes on
        parts.append(_line(a, b, INK, 1.5))
    parts.append(_line((left, top + deep), (right, top + deep), RESERVE, 1.5, "6 4"))
    arrows = ' marker-start="url(#arrow)" marker-end="url(#arrow)"'
    for at, extent in ((left - size, lap), (right + size, deep)):
        parts.append(_line((at, top), (at, top + extent), DIM, extra=arrows))
    parts.append(_text(width / 2, top + lap / 2 + size / 3,
                       f'{_("Recouvrement")} {fr(overlap)} mm', size))
    parts.append(_text(width / 2, top + (deep + lap) / 2 + size / 3,
                       f'{_("Bande réservée")} {fr(band)} mm', size))
    return parts


def _pieces(geometry: Mapping[str, Any], cans: int) -> list[str]:
    """An unseen shape over each piece that names its number and size. Pieces are numbered in
    reading order; a double flan is two pieces."""
    unseen = 'class="piece" fill="#000000" fill-opacity="0" pointer-events="all"'
    found: list[tuple[float, float, str, str, str]] = []  # y, x, tag, shape, size
    for disc in geometry["discs"]:
        x, y, d = (float(disc[k]) for k in ("x", "y", "d"))
        found.append((y, x, "circle", f'cx="{_n(x)}" cy="{_n(y)}" r="{_n(d / 2)}"',
                      f'{_("Diamètre")} {fr(disc["d"])} mm'))
    for flan in geometry["flans"]:
        x, y, w, h = (float(flan[k]) for k in ("x", "y", "w", "h"))
        text = (f'{_("Longueur")} {fr(Decimal(flan["w"]) / cans)} mm, '
                f'{_("Largeur")} {fr(flan["h"])} mm')
        for part in range(cans):
            left = x + part * w / cans
            found.append((y, left, "rect", f'x="{_n(left)}" y="{_n(y)}" '
                          f'width="{_n(w / cans)}" height="{_n(h)}"', text))
    parts = []
    for number, (_y, _x, tag, shape, text) in enumerate(sorted(found), 1):
        name = _("Pièce %(number)s") % {"number": number}
        parts.append(f'<{tag} {shape} {unseen} data-n="{number}" data-size={quoteattr(text)}>'
                     f'<title>{escape(f"{name} : {text}")}</title></{tag}>')
    return parts


def _legend(flans: bool, width: float, y: float, size: float, blank_fill: str) -> list[str]:
    keys = [(_("Matière nette"), f'fill="{blank_fill}"'), (_("Chute"), 'fill="url(#trim)"')]
    if flans:
        keys.insert(1, (_("Soudure"), f'fill="{RESERVE}"'))
    # Estimated text widths keep each swatch next to its name and the row centred.
    widths = [size * (2.2 + 0.55 * len(name)) for name, _fill in keys]
    left = (width - sum(widths) - size * 3 * (len(keys) - 1)) / 2
    parts = []
    for (name, fill), wide in zip(keys, widths):
        parts.append(_rect(left, y - size * 1.1, size * 1.6, size * 1.4,
                           f'{fill} stroke="{INK}" vector-effect="non-scaling-stroke"'))
        parts.append(_text(left + size * 2.2 + (wide - size * 2.2) / 2, y, name, size))
        left += wide + size * 3
    return parts


def render_simple(snapshot: Mapping[str, Any], title: str, grey: bool = False) -> str:
    """The simplified drawing (FS §11.5): sheet, pieces, soudure bands, waste, the two sheet
    dimensions, those of one piece, the soudure values and the count. No trims, pitches,
    margins, cut order or construction lines; the overlap is shown in a magnified detail.
    A legend ends the drawing and each piece names its number and size. It has its own white
    ground, so that the downloaded image reads on any viewer."""
    geometry = snapshot["plan"]["geometry"]
    product = snapshot["references"]["product"]
    width, height = (float(v) for v in geometry["bbox"])
    size = max(width, height) / 60
    flans = geometry["geometry"] == "rectangle"
    cans = int(product["cans_per_blank"]) if flans else 1  # a double flan is cut in two
    blank = _blank(grey)
    outline = _points(geometry["outline"])

    layers: dict[str, list[str]] = {name: [] for name in (
        "sheet", "trim", "blanks", "reserved", "lines", "outline", "dimensions", "labels",
        "detail", "legend", "pieces")}
    layers["sheet"].append(f'<polygon points="{outline}" fill="#ffffff"/>')
    layers["trim"].append(f'<polygon points="{outline}" fill="url(#trim)"/>')  # Chute
    for disc in geometry["discs"]:
        circle = 'cx="{}" cy="{}" r="{}"'.format(
            _n(float(disc["x"])), _n(float(disc["y"])), _n(float(disc["d"]) / 2))
        layers["blanks"].append(f'<circle {circle} fill="#ffffff"/>'
                                f'<circle {circle} {blank} data-i="{disc["i"]}" data-k="{disc["k"]}"/>')
    for flan in geometry["flans"]:
        x, y, w, h = (float(flan[k]) for k in ("x", "y", "w", "h"))
        layers["blanks"].append(
            _rect(x, y, w, h, 'fill="#ffffff"')
            + _rect(x, y, w, h, f'{blank} data-i="{flan["n"]}" data-k="{flan["m"]}"'))
    for zone in geometry["zones"]:
        x, y, w, h = (float(zone[k]) for k in ("x", "y", "w", "h"))
        layers["reserved"].append(_rect(
            x, y, w, h, f'fill="{RESERVE}" stroke="{RESERVE}" '  # solid: a hatch would not
            'vector-effect="non-scaling-stroke"'))  # show in a band this narrow
    scores = [line for line in geometry["cut_lines"] if line["kind"] == "score"]
    for line in scores:
        a, b = [[float(v) for v in line[key]] for key in ("from", "to")]
        layers["lines"].append(_line(a, b, SCORE, 1, "8 3 2 3"))
    if scores:  # named once, on the first piece
        x, top = (float(v) for v in scores[0]["from"])
        length = float(scores[0]["to"][1]) - top
        small = min(size, length / 15)
        layers["labels"].append(_text(x + small / 3, top + length / 2,
                                      _("coupé en 2 après soudure"), small, turn=True))
    layers["outline"].append(f'<polygon points="{outline}" fill="none" stroke="{INK}" '
                             'stroke-width="2.2" vector-effect="non-scaling-stroke"/>')

    # The workbook's words: a flan's "Longueur" is its shorter side.
    across, along = _("Largeur"), _("Longueur")
    names = {"SW": across, "H": across, "W": across, "SL": along, "Ws": along, "L": along,
             "Hw": along, "BBL": across, "D": _("Diamètre")}
    shown = []
    for item in geometry["dimensions"]:
        if item["id"] not in names:
            continue
        item = dict(item)
        if item["id"] == "Hw" and cans > 1:  # up to the score line
            piece = Decimal(item["value"]) / cans
            item["from"] = [str(Decimal(item["to"][0]) - piece), item["from"][1]]
            item["value"] = str(piece)
        item["label"] = f'{names[item["id"]]} {fr(item["value"])}'
        shown.append(item)
    layers["dimensions"] = _dimensions(shown, width, height, size)

    count = _("%(count)s pièces par feuille") % {"count": geometry["count"] * cans}
    notes = [count]
    if flans:
        notes.append(" · ".join(
            f"{name} : {fr(product[key])} mm" for name, key in (
                (_("Largeur de soudure (bande réservée)"), "reserve_band"),
                (_("Recouvrement de soudure"), "overlap_info")) if product.get(key)))
    for row, note in enumerate(notes):
        layers["labels"].append(_text(width / 2, height + size * (4 + 2 * row), note, size))

    patterns = _pattern("trim", TRIM, size * 0.6, cross=True)
    below = 0.0
    if flans and product.get("overlap_info") and Decimal(product.get("reserve_band") or 0):
        layers["detail"] = _overlap_detail(
            geometry["flans"][0], Decimal(product["reserve_band"]),
            Decimal(product["overlap_info"]), height, width, size, _blank_fill(grey))
        patterns += _pattern("overlap", OVERLAP, size * 0.4, ground="#ffffff")
        below = size * 13
    margin = size * 8
    layers["legend"] = _legend(flans, width, height + margin + below + size, size, _blank_fill(grey))
    below += size * 4
    layers["pieces"] = _pieces(geometry, cans)
    layers["sheet"].insert(0, _rect(-margin, -margin, width + 2 * margin,
                                    height + 2 * margin + below, 'fill="#ffffff"'))
    return _document(layers, title, count, width, height, margin, size, outline, patterns, below)
