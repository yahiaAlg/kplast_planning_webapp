"""Parameters for entries without a drawing (FS §9.5, assumptions)."""
from __future__ import annotations

from decimal import Decimal

from engine.types import TemplateParams

RESERVE_BAND = Decimal("2.5")  # at each end of BBL
WELD_OVERLAP = Decimal("0.45")  # information only, unconfirmed (V-19)
CANS_PER_BLANK = 1


def default_layout(part: str, diameter: Decimal | None,
                   profile: str) -> tuple[str, TemplateParams]:
    """(strategy, parameters). The scroll depth stays unset: the engine takes the sheet's own
    when it has one, else half the horizontal pitch."""
    if part == "body":
        return "FLAN_GUILLOTINE", TemplateParams(t1=Decimal("2.5"), t2=Decimal(3))
    if part == "drd":
        web = Decimal("1.2")
    else:
        web = Decimal("1.1") if diameter == 99 else Decimal(1)
    margin = Decimal("1.5")
    # A straight-edged sheet cannot take the scroll layout.
    strategy = "STAGGERED_SCROLL" if profile == "scroll" else "STAGGERED_RECT"
    return strategy, TemplateParams(web=web, margin_side=margin, margin_top=margin,
                                    min_edge_clearance=web)
