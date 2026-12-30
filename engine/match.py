"""PSF entries compared on their full dimension set, with typing hints (FS §5.6, §5.7).
Pure Python: results carry codes and field names, the UI words them."""
from __future__ import annotations

import hashlib
from collections.abc import Hashable, Iterable, Mapping
from dataclasses import astuple, dataclass, replace
from decimal import Decimal

from engine.numbers import EPS, PI, precise


@dataclass(frozen=True)
class DimensionSet:
    """What identifies an entry. The article, its supply form, the margins, the temper, the
    soudure values and the strategy are not part of it."""
    nature: str
    thickness: Decimal | None
    sheet_width: Decimal | None  # SW, or H of a scroll sheet
    sheet_length: Decimal | None  # SL, or Ws
    part: str  # body, drd, end, eoe
    diameter: Decimal | None
    can_height: Decimal | None
    flan_height: Decimal | None = None  # Hw
    flan_length: Decimal | None = None  # BBL
    cans_per_blank: int | None = None
    blank_diameter: Decimal | None = None

    def fingerprint(self) -> str:
        def text(value: object) -> str:
            if value is None:
                return ""
            if isinstance(value, Decimal):
                return str(value.quantize(EPS))
            return str(value)
        joined = "|".join(map(text, astuple(self)))
        return hashlib.sha256(joined.encode()).hexdigest()


# Fields that are dimensions; nature and part type are not.
NUMERIC = ("thickness", "sheet_width", "sheet_length", "diameter", "can_height",
           "flan_height", "flan_length", "cans_per_blank", "blank_diameter")
SHEET = ("thickness", "sheet_width", "sheet_length")
TOLERANCE = {"sheet_width": Decimal(1), "sheet_length": Decimal(1),  # mm; others exact
             "flan_height": Decimal("0.05"), "flan_length": Decimal("0.05"),
             "blank_diameter": Decimal("0.05")}

MATCH, CLOSE, SAME_PART, NEW = "match", "close", "same_part", "new"


@dataclass(frozen=True)
class Difference:
    field: str
    typed: object
    known: object


@dataclass(frozen=True)
class Hint:
    """A hint warns and never blocks."""
    code: str
    field: str


@dataclass(frozen=True)
class CheckResult:
    kind: str                          # MATCH, CLOSE, SAME_PART or NEW
    entry: Hashable | None = None      # the caller's key of the entry found
    # On a match: the typed values replaced by stored ones, all within tolerance.
    differences: tuple[Difference, ...] = ()
    hints: tuple[Hint, ...] = ()


def _within(name: str, typed: object, known: object) -> bool:
    if typed is None or known is None:
        return typed is known
    return abs(typed - known) <= TOLERANCE.get(name, 0)  # type: ignore[operator]


def _outside(typed: DimensionSet, known: DimensionSet) -> list[str]:
    return [f for f in NUMERIC if not _within(f, getattr(typed, f), getattr(known, f))]


def _distance(typed: DimensionSet, known: DimensionSet) -> Decimal:
    """Sum of relative gaps: only used to choose between several candidates."""
    total = Decimal(0)
    for name in NUMERIC:
        a, b = getattr(typed, name), getattr(known, name)
        if a != b:
            total += Decimal(1) if a is None or b is None else Decimal(abs(a - b)) / (abs(b) or 1)
    return total


def _same_identity(typed: DimensionSet, known: DimensionSet) -> bool:
    return typed.nature == known.nature and typed.part == known.part


def _is_match(typed: DimensionSet, known: DimensionSet) -> bool:
    return _same_identity(typed, known) and not _outside(typed, known)


def _nearest(typed: DimensionSet, found: list[tuple[Hashable, DimensionSet]]
             ) -> tuple[Hashable, DimensionSet]:
    """Same sheet first, then the smallest relative gaps."""
    return min(found, key=lambda e: (bool(set(_outside(typed, e[1])) & set(SHEET)),
                                     _distance(typed, e[1])))


def differing(typed: DimensionSet, known: DimensionSet) -> tuple[Difference, ...]:
    """The dimensions outside tolerance."""
    return tuple(Difference(f, getattr(typed, f), getattr(known, f))
                 for f in _outside(typed, known))


@precise
def closest(typed: DimensionSet,
            entries: Iterable[tuple[Hashable, DimensionSet]]) -> Hashable | None:
    """The nearest entry of the same steel type and part, however far (FS §10.2)."""
    found = [e for e in entries if _same_identity(typed, e[1])]
    return _nearest(typed, found)[0] if found else None


@precise
def check(typed: DimensionSet, entries: Iterable[tuple[Hashable, DimensionSet]],
          sheets: Iterable[tuple[Decimal | None, Decimal | None]] = ()) -> CheckResult:
    """Compare typed dimensions with the live entries; the first kind that applies wins.
    `sheets` are the (mean width Ws, bounding width B) of the known scroll sheets."""
    live = list(entries)

    matches = [e for e in live if _is_match(typed, e[1])]
    close = [e for e in live if _same_identity(typed, e[1]) and len(_outside(typed, e[1])) == 1]
    same = [e for e in live if _same_identity(typed, e[1])
            and not set(_outside(typed, e[1])) & {*SHEET, "diameter"}]
    kind, found = next(((k, f) for k, f in ((MATCH, matches), (CLOSE, close), (SAME_PART, same))
                        if f), (NEW, []))
    hinted = () if kind == MATCH else tuple(hints(typed, live, sheets))
    if not found:
        return CheckResult(NEW, hints=hinted)
    key, known = _nearest(typed, found)
    changed = tuple(Difference(f, getattr(typed, f), getattr(known, f)) for f in NUMERIC
                    if getattr(typed, f) != getattr(known, f))
    return CheckResult(kind, key, changed, hinted)


@precise
def hints(typed: DimensionSet, entries: Iterable[tuple[Hashable, DimensionSet]] = (),
          sheets: Iterable[tuple[Decimal | None, Decimal | None]] = ()) -> list[Hint]:
    found = []
    height, length, cans = typed.flan_height, typed.flan_length, typed.cans_per_blank or 1
    diameter = typed.diameter

    if height is not None and length is not None:
        # The shorter side is typed per can (Hw / u), the other one is BBL.
        swapped = replace(typed, flan_height=length * cans, flan_length=height / cans)
        if any(_is_match(swapped, known) for _, known in entries):
            found.append(Hint("H-SWAP", "flan_length"))
    typed_length = typed.sheet_length
    if typed.part != "body" and typed_length is not None and any(
            bounding is not None and abs(typed_length - bounding) <= 1
            and (mean is None or abs(typed_length - mean) > 1) for mean, bounding in sheets):
        found.append(Hint("H-BOUNDING-WIDTH", "sheet_length"))
    if diameter is None:
        return found
    if typed.part == "body":
        if length is not None and abs(length - PI * diameter) > 3:
            found.append(Hint("H-FLAN-LENGTH", "flan_length"))
        if height is not None and typed.can_height is not None \
                and not 3 <= height / cans - typed.can_height <= 5:
            found.append(Hint("H-FLAN-HEIGHT", "flan_height"))
    elif typed.part in ("end", "eoe") and typed.blank_diameter is not None \
            and not 14 <= typed.blank_diameter - diameter <= 19:
        found.append(Hint("H-BLANK", "blank_diameter"))
    return found


def notices(typed: Mapping[str, object], known: Mapping[str, object]) -> list[Difference]:
    """Temper, soudure band and weld overlap: shown when they differ, never change a result."""
    return [Difference(f, typed[f], known[f]) for f in ("grade", "reserve_band", "overlap")
            if typed.get(f) not in (None, "") and known.get(f) not in (None, "")
            and typed[f] != known[f]]


# --- Raw material by thickness and width (update 3.5) ----------------------------------------
Size = tuple[Decimal, Decimal]  # (thickness, width)


def size_matches(thickness: Decimal | None, width: Decimal | None,
                 sizes: Iterable[tuple[Hashable, Decimal, Decimal]]) -> list[Hashable]:
    """Keys of the (key, thickness, width) of the typed size; a value not typed (None) does not
    filter. Thickness is exact, width within tolerance; exact widths, when any, leave the
    others out."""
    found = [s for s in sizes
             if (thickness is None
                 or abs(s[1] - thickness) <= TOLERANCE.get("thickness", Decimal(0)))
             and (width is None or abs(s[2] - width) <= TOLERANCE["sheet_width"])]
    exact = [s for s in found if width is None or s[2] == width]
    return [s[0] for s in exact or found]


@precise
def closest_sizes(thickness: Decimal | None, width: Decimal | None, sizes: Iterable[Size],
                  limit: int = 3) -> list[Size]:
    """The distinct known sizes nearest to the typed one, by the sum of the relative gaps of
    the values typed."""
    def gap(size: Size) -> tuple[Decimal, Decimal, Decimal]:
        total = sum((abs(known - typed) / known
                     for typed, known in zip((thickness, width), size) if typed is not None),
                    Decimal(0))
        return total, *size

    if thickness is None and width is None:
        return []
    return sorted(set(sizes), key=gap)[:limit]


# --- Entries proposed while dimensions are typed (update 3.5) --------------------------------
SUGGESTED = ("flan_height", "flan_length", "diameter", "can_height", "sheet_length")
NEAR = Decimal("0.1")  # relative gap beyond which a value that is not a prefix is not proposed


def plain(value: object) -> str:
    """A value as it would be typed, with a point and no trailing zeros."""
    return f"{value.normalize():f}" if isinstance(value, Decimal) else str(value)


def matching(typed: DimensionSet,
             entries: Iterable[tuple[Hashable, DimensionSet]]) -> list[Hashable]:
    """Keys of every entry the complete typed set matches within tolerance."""
    return [key for key, known in entries if _is_match(typed, known)]


@precise
def suggest(typed: DimensionSet, entries: Iterable[tuple[Hashable, DimensionSet]], field: str,
            text: str, limit: int = 5) -> list[Hashable]:
    """Keys of the entries to propose while `field` is typed as `text`; `typed` is partial
    (None: not typed). Only the typed steel. An entry qualifies when its value of `field`
    starts with the text, or is within NEAR of the typed number. Order: same part, same sheet,
    prefix before close value, then the smallest relative gaps."""
    text = text.strip().replace(",", ".")
    if not text:
        return []
    number = getattr(typed, field)
    ranked = []
    for key, known in entries:
        value = getattr(known, field)
        if known.nature != typed.nature or value is None:
            continue
        prefix = plain(value).startswith(text)
        if not prefix and (number is None or abs(value - number) > NEAR * abs(value)):
            continue
        other_sheet = any(
            name != field and getattr(typed, name) is not None
            and not _within(name, getattr(typed, name), getattr(known, name)) for name in SHEET)
        gap = Decimal(0)
        for name in NUMERIC:
            a, b = getattr(typed, name), getattr(known, name)
            if a is not None:
                gap += Decimal(1) if b is None else Decimal(abs(a - b)) / (abs(b) or 1)
        ranked.append(((known.part != typed.part, other_sheet, not prefix, gap), key))
    return [key for _, key in sorted(ranked, key=lambda r: r[0])[:limit]]
