"""PSF codes: D + dimension(2) + nature + reference type + cut(2) + phase + execution.
The catalogue passed in must be the published version (BR-03). Codes are never repaired."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from .types import EngineError

FAMILY, PHASE = "D", "1"
NATURES = {"1": "Fer blanc", "2": "Fer chromé"}
REF_TYPES = {"1": "Flan", "2": "Disque"}
EXECUTIONS = {"1": "Coupe droite", "2": "Coupe quinconce zig-zag"}
EXECUTION_BY_STRATEGY = {"FLAN_GUILLOTINE": "1", "STRAIGHT_GRID": "1",
                         "STAGGERED_RECT": "2", "STAGGERED_SCROLL": "2"}


@dataclass(frozen=True)
class Catalogue:
    dimensions: dict   # code -> label
    cuts: dict         # cut -> (ref_type, label)
    natures: Optional[dict] = None  # digit -> label; None: the built-in NATURES


@dataclass(frozen=True)
class SheetCode:
    dimension: Optional[str]
    nature: str


@dataclass(frozen=True)
class ProductCode:
    ref_type: str
    cut: str


@dataclass(frozen=True)
class Segment:
    name: str
    value: str
    valid: bool
    label: str = ""
    message: str = ""


@dataclass(frozen=True)
class ParsedCode:
    code: str
    segments: tuple

    @property
    def valid(self) -> bool:
        return len(self.segments) == 7 and all(s.valid for s in self.segments)

    @property
    def designation(self) -> str:
        if not self.valid:
            return ""
        family, dimension, nature, ref_type, cut, _, execution = (s.label for s in self.segments)
        return " — ".join((family, dimension, nature, f"{ref_type} {cut}", execution))


def parse(code: str, catalogue: Catalogue, sheet: SheetCode | None = None, product: ProductCode | None = None) -> ParsedCode:
    """One result per segment, checked against the catalogue, then sheet and product."""
    if len(code) != 9:
        return ParsedCode(code, (Segment("code", code, False,
                                         message="Le code doit avoir 9 caractères"),))

    def segment(name: str, value: str, label: str | None, mismatch: str = "") -> Segment:
        if label is None:
            return Segment(name, value, False, message="Valeur inconnue")
        return Segment(name, value, not mismatch, label, mismatch)

    dimension, nature, ref_type = code[1:3], code[3], code[4]
    cut, phase, execution = code[5:7], code[7], code[8]
    cut_entry = catalogue.cuts.get(cut)
    cut_label = cut_entry[1] if cut_entry and cut_entry[0] == ref_type else None

    return ParsedCode(code, (
        segment("family", code[0], "Découpe" if code[0] == FAMILY else None),
        segment("dimension", dimension, catalogue.dimensions.get(dimension),
                "Ne correspond pas à la feuille"
                if sheet and dimension != sheet.dimension else ""),
        segment("nature", nature, (catalogue.natures or NATURES).get(nature),
                "Ne correspond pas à la feuille" if sheet and nature != sheet.nature else ""),
        segment("ref_type", ref_type, REF_TYPES.get(ref_type),
                "Ne correspond pas au produit"
                if product and ref_type != product.ref_type else ""),
        segment("cut", cut, cut_label,
                "Ne correspond pas au produit" if product and cut != product.cut else ""),
        segment("phase", phase, "Découpe" if phase == PHASE else None),
        segment("execution", execution, EXECUTIONS.get(execution)),
    ))


ERROR_CODES = {"dimension": "E-CODE-DIM", "nature": "E-CODE-NATURE", "ref_type": "E-CODE-TYPE",
               "cut": "E-CODE-CUT", "execution": "E-CODE-EXEC"}


def generate(catalogue: Catalogue, *, dimension: str | None, nature: str, ref_type: str, cut: str, execution: str, sheet: SheetCode | None = None, product: ProductCode | None = None) -> tuple[ParsedCode | None, list[dict[str, str]]]:
    """Builder. Returns (ParsedCode or None, warnings)."""
    if not dimension or (sheet and not sheet.dimension):
        return None, [{"code": "W-NOCODE", "severity": "warning"}]
    code = f"{FAMILY}{dimension}{nature}{ref_type}{cut}{PHASE}{execution}"
    parsed = parse(code, catalogue, sheet, product)
    if not parsed.valid:
        bad = next(s for s in parsed.segments if not s.valid)
        raise EngineError(ERROR_CODES.get(bad.name, "E-CODE"), bad.message, bad.name)
    return parsed, []


def for_plan(catalogue: Catalogue, sheet: SheetCode, product: ProductCode, strategy: str) -> tuple[ParsedCode | None, list[dict[str, str]]]:
    return generate(catalogue, dimension=sheet.dimension, nature=sheet.nature,
                    ref_type=product.ref_type, cut=product.cut,
                    execution=EXECUTION_BY_STRATEGY[strategy], sheet=sheet, product=product)
