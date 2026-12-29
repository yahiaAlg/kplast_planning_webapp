"""Article codes and designations of the process workbook (FS §4.5), used exactly as written.
Codes repeat, so a line is found by its product and sheet, never by its code."""
from __future__ import annotations

import json
from decimal import Decimal
from pathlib import Path
from typing import Any

from refdata import lists

LINES: list[dict[str, str]] = json.loads(
    (Path(__file__).parent / "workbook_lines.json").read_text(encoding="utf-8"))
_BY_PRODUCT = {r["product"]: r for r in LINES}


def line(product: str, sheet: str) -> dict[str, str] | None:
    row = _BY_PRODUCT.get(product)
    return row if row and row["sheet"] == sheet else None


def sheet_of(product: str) -> str:
    return _BY_PRODUCT.get(product, {}).get("sheet", "")


def raw_of(internal_id: str) -> str:
    return next((r["raw"] for r in LINES if r["sheet"] == internal_id), "")


NEW_PREFIX = "N-"  # internal key of a product saved with a new entry (BR-23: never shown)


def product_label(product: str, code: str = "", designation: str = "") -> str:
    row = _BY_PRODUCT.get(product)
    if row:
        return f"{row['code']} — {row['designation']}"
    if designation and product.startswith(NEW_PREFIX):
        return f"{code or 'proposé'} — {designation}"
    return product


def sheet_label(internal_id: str, nature: Any, thickness: Any, width: Any, length: Any) -> str:
    """Raw material wording and length; sheets outside the workbook follow its pattern."""
    def mm(value: Any) -> str:
        return format(Decimal(str(value)).normalize(), "f").replace(".", ",") if value else "?"
    raw = raw_of(internal_id)
    if not raw:
        steel = lists.steel_word(str(nature))
        raw = f"{steel} Nu B {mm(thickness)}x{mm(width)}mm"
    return f"{raw} × {mm(length)}"


def listed(code: str, sheet: str = "", product: str = "") -> list[dict[str, str]]:
    return [r for r in LINES if r["code"] == code
            and sheet in ("", r["sheet"]) and product in ("", r["product"])]
