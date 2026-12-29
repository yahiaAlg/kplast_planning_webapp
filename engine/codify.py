"""Code and designation of a new entry (FS §5.1, §5.4, §5.5, §5.8) and the places of dimension
codes (FS §5.9). Pure Python. Codes of the listed products are stored, never derived here."""
from __future__ import annotations

import re
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal

from engine.match import DimensionSet
from engine.material import TYPES, mm
from engine.numbers import EPS
from engine.psf import EXECUTION_BY_STRATEGY, FAMILY, PHASE
from engine.types import EngineError

FIRST_MOVABLE, FIRST_PLACE, STEP, LAST_PLACE = 13, 15, 5, 99  # 01-12 never move
CUT_RANGES = {"body": (1, 10), "drd": (20, 29), "end": (30, 39), "eoe": (40, 49)}

DimensionKey = tuple[Decimal, Decimal, Decimal]  # thickness, first, second
CutUse = tuple[str, Decimal | None]              # part, can diameter


def dimension_key(thickness: Decimal, first: Decimal, second: Decimal) -> DimensionKey:
    """A sheet size code: SW x SL, or H x Ws, rounded to the millimetre."""
    return (thickness.quantize(EPS), first.quantize(Decimal(1), ROUND_HALF_UP),
            second.quantize(Decimal(1), ROUND_HALF_UP))


def cut_use(cut: str, label: str) -> CutUse:
    """What a catalogue cut reference is for: the part from its range, the diameter from its
    label ("END 52 mm")."""
    number = int(cut)
    part = next((p for p, (low, high) in CUT_RANGES.items() if low <= number <= high), "")
    found = re.search(r"(\d+(?:[.,]\d+)?)\s*mm", label)
    return part, Decimal(found[1].replace(",", ".")) if found else None


def place(new: DimensionKey,
          occupied: Mapping[int, DimensionKey]) -> tuple[int | None, list[tuple[int, int]]]:
    """(place, moves as (old, new)) for a size with no code, among the movable places.
    (None, []) when the range is full."""
    taken = {code: key for code, key in occupied.items() if code >= FIRST_MOVABLE}
    if not taken:
        return FIRST_PLACE, []
    later = min((code for code, key in taken.items() if key > new), default=None)
    if later is None:
        highest = max(taken)
        if highest + STEP <= LAST_PLACE:
            return highest + STEP, []
        if highest < LAST_PLACE:
            return (highest + 1 + LAST_PLACE) // 2, []
        return _shift(taken, None, highest)
    earlier = max((code for code, key in taken.items() if key < new and code < later),
                  default=None)
    low = FIRST_MOVABLE - 1 if earlier is None else earlier
    if later - low > 1:
        return (low + later) // 2, []
    return _shift(taken, later, earlier)


def _shift(taken: Mapping[int, DimensionKey], later: int | None,
           earlier: int | None) -> tuple[int | None, list[tuple[int, int]]]:
    """Move the later codes up to the next vacant place, else the earlier ones down."""
    if later is not None:
        vacant = next((c for c in range(later, LAST_PLACE + 1) if c not in taken), None)
        if vacant is not None:
            return later, [(c, c + 1) for c in range(later, vacant)]
    if earlier is not None:
        vacant = next((c for c in range(earlier, FIRST_MOVABLE - 1, -1) if c not in taken), None)
        if vacant is not None:
            return earlier, [(c, c - 1) for c in range(vacant + 1, earlier + 1)]
    return None, []


@dataclass(frozen=True)
class Proposal:
    code: str                  # "" while a segment has no place
    designation: str
    dimension: str | None
    cut: str | None
    execution: str
    proposed_dimension: bool   # "proposé": not in a published catalogue
    proposed_cut: bool
    moves: tuple[tuple[str, str], ...] = ()  # (old, new) dimension codes, applied at validation


def designation(nature: str, part: str, diameter: Decimal, steel: str | None = None) -> str:
    """The workbook pattern (FS §5.5)."""
    name = {"body": "Corps 3 pieces", "drd": "Corps 2 pieces DRD",
            "end": "Couvercle END", "eoe": "Couvercle EOE"}[part]
    return f"Feuille {steel or TYPES[nature]} Nu {name} Ø{mm(diameter)}"


def propose(typed: DimensionSet, strategy: str, *,
            codes: Sequence[tuple[str, DimensionKey]],
            cuts: Mapping[str, CutUse],
            reserved_codes: Sequence[tuple[str, DimensionKey]] = (),
            reserved_cuts: Mapping[str, CutUse] | None = None,
            listed: Collection[str] = (), steel: str | None = None) -> Proposal:
    """`codes` and `cuts` are those of the published catalogue with every sheet size known under
    them; the `reserved_` ones are held by draft entries. A proposed cut never completes a code
    of `listed` (FS §4.5)."""
    part, diameter = typed.part, typed.diameter
    if (part not in CUT_RANGES or diameter is None or typed.thickness is None
            or typed.sheet_width is None or typed.sheet_length is None):
        raise EngineError("E-INPUT", "Part, diameter and sheet size are required.")
    reserved_cuts = reserved_cuts or {}
    execution = EXECUTION_BY_STRATEGY[strategy]

    key = dimension_key(typed.thickness, typed.sheet_width, typed.sheet_length)
    moves: list[tuple[int, int]] = []
    dimension = min((c for c, k in codes if k == key), default=None)
    proposed_dimension = dimension is None
    if dimension is None:
        dimension = min((c for c, k in reserved_codes if k == key), default=None)
    if dimension is None:
        number, moves = place(key, {int(c): k for c, k in [*reserved_codes, *codes]})
        dimension = None if number is None else f"{number:02d}"

    def assemble(cut: str) -> str:
        ref_type = "1" if part == "body" else "2"
        return f"{FAMILY}{dimension}{typed.nature}{ref_type}{cut}{PHASE}{execution}"

    # Ø70 and Ø73 bodies share a cut.
    wanted = (part, Decimal(73) if part == "body" and diameter == 70 else diameter)
    cut = min((c for c, use in cuts.items() if use == wanted), default=None)
    proposed_cut = cut is None
    if cut is None:
        cut = min((c for c, use in reserved_cuts.items() if use == wanted), default=None)
    if cut is None:
        low, high = CUT_RANGES[part]
        cut = next((c for c in (f"{n:02d}" for n in range(low, high + 1))
                    if c not in cuts and c not in reserved_cuts
                    and (dimension is None or assemble(c) not in listed)), None)

    return Proposal(
        code=assemble(cut) if dimension and cut else "",
        designation=designation(typed.nature, part, diameter, steel),
        dimension=dimension, cut=cut, execution=execution,
        proposed_dimension=proposed_dimension, proposed_cut=proposed_cut,
        moves=tuple((f"{a:02d}", f"{b:02d}") for a, b in moves))
