from __future__ import annotations

from typing import Any
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Optional, Protocol

from .numbers import ZERO, out

Point = tuple[Decimal, Decimal]


class EngineError(Exception):
    def __init__(self, code: str, message: str, field: str = "") -> None:
        super().__init__(message)
        self.code, self.message, self.field = code, message, field

    issues: list[Issue]  # set by calculate() on invalid geometry


@dataclass(frozen=True)
class Issue:
    code: str
    message: str
    count: int = 1


@dataclass(frozen=True)
class SheetSpec:
    profile: str                       # "rect" | "scroll"
    thickness: Decimal
    width: Optional[Decimal] = None    # SW
    length: Optional[Decimal] = None   # SL
    height: Optional[Decimal] = None   # H
    mean_width: Optional[Decimal] = None  # Ws
    scroll_depth: Optional[Decimal] = None
    rolling_direction: str = "length"

    @property
    def area(self) -> Decimal:
        if self.profile == "scroll":
            return self.mean_width * self.height
        return self.width * self.length

    @property
    def disc_wl(self) -> tuple:
        """(W vertical, L horizontal) rectangle for straight-edge disc layouts."""
        if self.profile == "scroll":
            return self.height, self.mean_width
        return self.width, self.length


@dataclass(frozen=True)
class ProductSpec:
    geometry: str                      # "rectangle" | "disc"
    welding_height: Optional[Decimal] = None   # Hw
    blank_length: Optional[Decimal] = None     # BBL
    inside_diameter: Optional[Decimal] = None  # Ds
    blank_diameter: Optional[Decimal] = None   # D
    cans_per_blank: int = 1
    reserve_band: Decimal = Decimal("2.5")


@dataclass(frozen=True)
class TemplateParams:
    t1: Optional[Decimal] = None
    t2: Optional[Decimal] = None
    web: Optional[Decimal] = None
    margin_side: Optional[Decimal] = None
    margin_top: Optional[Decimal] = None
    min_edge_clearance: Decimal = ZERO
    scroll_depth: Optional[Decimal] = None
    # Explicit counts override the computed fit (then checked by validation).
    n: Optional[int] = None
    m: Optional[int] = None
    columns: Optional[int] = None
    rows: Optional[int] = None
    expected_count: Optional[int] = None
    drawing_validated: bool = False


def require(**values: object) -> None:
    for name, value in values.items():
        if value is None:
            raise EngineError("E-INPUT", f"Missing value: {name}", name)


@dataclass(frozen=True)
class Flan:
    n: int   # strip, 1 = right-hand
    m: int   # row, 1 = top
    x: Decimal
    y: Decimal
    w: Decimal
    h: Decimal


@dataclass(frozen=True)
class Disc:
    i: int
    k: int
    x: Decimal
    y: Decimal
    d: Decimal


@dataclass(frozen=True)
class Zone:
    kind: str
    x: Decimal
    y: Decimal
    w: Decimal
    h: Decimal


@dataclass(frozen=True)
class Line:
    kind: str      # strip | cross | score | overlap
    seq: int
    start: tuple
    end: tuple


@dataclass(frozen=True)
class Dimension:
    id: str
    start: tuple
    end: tuple
    value: Decimal
    side: str


def _plain(value: object) -> Any:
    if isinstance(value, Decimal):
        return out(value)
    if isinstance(value, (tuple, list)):
        return [_plain(v) for v in value]
    if isinstance(value, dict):
        return {k: _plain(v) for k, v in value.items()}
    if hasattr(value, "__dataclass_fields__"):
        names = {"start": "from", "end": "to"}  # API contract §12
        return {names.get(k, k): _plain(getattr(value, k)) for k in value.__dataclass_fields__}
    return value


@dataclass
class LayoutResult:
    strategy: str
    geometry: str
    outline: list
    discs: list = field(default_factory=list)
    flans: list = field(default_factory=list)
    zones: list = field(default_factory=list)
    cut_lines: list = field(default_factory=list)
    dimensions: list = field(default_factory=list)
    info: dict = field(default_factory=dict)

    @property
    def count(self) -> int:
        return len(self.flans) if self.geometry == "rectangle" else len(self.discs)

    @property
    def bbox(self) -> tuple:
        return (max(x for x, _ in self.outline), max(y for _, y in self.outline))

    def to_dict(self) -> dict:
        data = _plain(self)
        data.update(count=self.count, bbox=_plain(self.bbox))
        return data


class LayoutStrategy(Protocol):
    code: str
    geometry: str

    def supports(self, sheet: SheetSpec, product: ProductSpec) -> bool: ...

    def layout(self, sheet: SheetSpec, product: ProductSpec,
               params: TemplateParams) -> LayoutResult: ...


def rectangle(width: Decimal, height: Decimal) -> list:
    return [(ZERO, ZERO), (width, ZERO), (width, height), (ZERO, height)]
