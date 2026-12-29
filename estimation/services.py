"""Period estimation: materials, sheets, hours, load and cost. Gross requirements only.

`demand` is a list of dicts, one per month and format:
    {"month": date, "can_format": CanFormat, "cans": int,
     "sources": {role: "stamped"|"bought"},   # optional override
     "reject": {role: Decimal}}               # optional, stamped parts
"""
from __future__ import annotations

from typing import Any, Callable, cast, Iterable, Mapping, TypeVar
from django.contrib.auth.models import User
from cutting.planning import Built
from refdata import lists
from refdata.models import CuttingProduct, FormatPart, Sheet
from typing import TYPE_CHECKING
if TYPE_CHECKING:
    from django_stubs_ext import StrOrPromise
from calendar import monthrange
from datetime import date
from decimal import Decimal

from django.db import transaction
from django.db.models import Sum
from django.utils.translation import gettext_lazy as _

from core.context import acting_as
from core.errors import ServiceError
from core.permissions import require
from cutting.planning import build_plan, reference_warnings
from engine import ENGINE_VERSION
from engine.balance import quantities
from engine.material import coil_usage
from engine.numbers import ceil, precise
from engine.types import EngineError
from estimation import rules
from estimation.models import (ConsumptionRate, Estimate, EstimateLine, Machine, MachineProfile,
                               Material, UnitPrice)
from refdata.models import CanFormat, Compatibility, CuttingProduct, FormatPart, LayoutTemplate
from refdata.specs import sheet_spec

Role = CuttingProduct.Role
STAMPED, BOUGHT = FormatPart.Source.STAMPED, FormatPart.Source.BOUGHT


_M = TypeVar("_M", ConsumptionRate, UnitPrice)

def _invalid(message: StrOrPromise, field: str = "demand") -> ServiceError:
    return ServiceError("E-INPUT", message, field, 400)


class _Run:
    """One estimate: cached reference data, lines, resources and warnings."""

    def __init__(self, calendar: Mapping[str, Any], profiles: Iterable[MachineProfile], rate_pins: Iterable[ConsumptionRate], price_pins: Iterable[UnitPrice]) -> None:
        self.calendar = calendar
        self.rate_pins = {r.pk for r in rate_pins}
        self.price_pins = {p.pk for p in price_pins}
        draft = ConsumptionRate.Status.DRAFT
        self.rates = list(ConsumptionRate.objects.exclude(status=draft))
        self.prices = list(UnitPrice.objects.exclude(status=draft))
        self.machines = list(Machine.objects.filter(status=Machine.Status.ACTIVE).order_by("name"))
        self.profiles = {p.machine_id: p for p in MachineProfile.objects.filter(
            status=MachineProfile.Status.ACTIVE, is_default=True)}
        self.profiles.update({p.machine_id: p for p in profiles})
        self.plans: dict[int, Built] = {}
        self.lines: list[EstimateLine] = []
        self.resources: list[dict[str, Any]] = []
        self.warnings: list[dict[str, str]] = []
        self.used: dict[str, dict[str, int]] = {name: {} for name in
                     ("rates", "prices", "profiles", "products", "sheets", "templates")}
        self.partial = False

    def warn(self, code: str, **detail: object) -> None:
        item = {"code": code, "severity": "warning",
                **{k: str(v) for k, v in detail.items() if v not in (None, "")}}
        if item not in self.warnings:
            self.warnings.append(item)

    def use(self, kind: str, record: Any) -> None:
        self.used[kind][str(record.pk)] = record.version

    # --- rate and price resolution -----------------------------------------

    def _pick(self, records: Iterable[_M], pins: set[int], cutoff: date, matches: Callable[[_M], object], rank: Callable[[_M], tuple[Any, ...]]) -> _M | None:
        """A pinned version wins; otherwise the latest active one effective by `cutoff`."""
        found = [r for r in records if matches(r)]
        pinned = [r for r in found if r.pk in pins]
        found = pinned or [r for r in found
                           if r.status == r.Status.ACTIVE and r.effective_from <= cutoff]
        return max(found, default=None,
                   key=lambda r: (*rank(r), r.effective_from, r.version, r.pk))

    def rate(self, material: str, month_end: date, can_format: CanFormat, part_kind: str = "", diameter: Decimal | None = None) -> ConsumptionRate | None:
        return self._pick(
            self.rates, self.rate_pins, month_end,
            lambda r: (r.material == material and r.part_kind in ("", part_kind)
                       and r.can_format_id in (None, can_format.pk)
                       and (r.diameter is None or r.diameter == diameter)),
            lambda r: (r.can_format_id is not None, r.diameter is not None, bool(r.part_kind)))

    def price(self, material: str, month: date, diameter: Decimal | None = None) -> tuple[UnitPrice | None, bool]:
        """(price, later). A-6: in force on the month's first day, else the earliest later."""
        def matches(p: UnitPrice) -> bool:
            return p.material == material and (p.diameter is None or p.diameter == diameter)

        found = self._pick(self.prices, self.price_pins, month, matches,
                           lambda p: (p.diameter is not None,))
        if found:
            return found, False
        later = [p for p in self.prices if matches(p) and p.status == p.Status.ACTIVE]
        return min(later, default=None, key=lambda p: (
            p.effective_from, p.diameter is None, -p.version, -p.pk)), True

    # --- lines -------------------------------------------------------------

    def add(self, month: date, can_format: CanFormat, material: str, quantity: Decimal, *, part: str = "", sheets: int | None = None, rate: ConsumptionRate | None = None,
            diameter: Decimal | None = None, margin_scrap: Decimal | None = None) -> None:
        quantity = rules.quantize(quantity)
        unit = rules.UNITS[material]
        price, later = self.price(material, month, diameter)
        cost = None
        if price:
            cost = rules.cost_of(quantity, unit, price.amount, price.unit)
            self.use("prices", price)
            if later and cost is not None:  # flagged, but priced: not partial
                self.warn("W-NOPRICE", material=material, diameter=diameter,
                          later_price=price.effective_from)
        if cost is None:
            self.partial = True
            self.warn("W-NOPRICE", material=material, diameter=diameter)
        if rate:
            self.use("rates", rate)
        self.lines.append(EstimateLine(
            month=month, can_format=can_format, part=part, material=material,
            quantity=quantity, unit=unit, sheets=sheets,
            margin_scrap=rules.quantize(margin_scrap) if margin_scrap else None,
            price=price.amount if price and cost is not None else None, cost=cost,
            rate=rate, unit_price=price if cost is not None else None))

    def add_rated(self, month: date, can_format: CanFormat, material: str, *, part: str = "", part_kind: str = "", diameter: Decimal | None = None,
                  **basis: Any) -> Decimal | None:
        rate = self.rate(material, _month_end(month), can_format, part_kind, diameter)
        if rate is None:
            self.partial = True
            self.warn("W-NOPRICE", material=material, format=can_format, missing="rate")
            return None
        quantity = rules.rate_quantity(rate.basis, rate.value, **basis)
        self.add(month, can_format, material, quantity, part=part, rate=rate)
        return quantity

    # --- parts -------------------------------------------------------------

    def plan(self, product: CuttingProduct | None, role: str) -> Built:
        """Drawing-validated layout of a stamped part, computed once per product."""
        if product is None:
            raise ServiceError("E-TEMPLATE", _("Aucun plan de découpe pour cette pièce."),
                               role, 422)
        if product.pk not in self.plans:
            template = (LayoutTemplate.objects.filter(
                product=product, status=LayoutTemplate.Status.ACTIVE,
                validation=LayoutTemplate.Validation.DRAWING,
                sheet__status=LayoutTemplate.Status.ACTIVE)
                .exclude(sheet_id__in=Compatibility.objects.filter(
                    product=product, state=Compatibility.State.BLOCKED).values("sheet_id"))
                .select_related("sheet").order_by("-version", "pk").first())
            if template is None:
                raise ServiceError(
                    "E-TEMPLATE", _("Aucun gabarit sur plan actif pour %(p)s.") % {"p": product},
                    role, 422)
            self.plans[product.pk] = build_plan(product, template.sheet, template.strategy,
                                                strict=True)
        built = self.plans[product.pk]
        for warning in built.plan.warnings:
            if warning["code"] == "W-SRC":
                self.warn("W-SRC", register=warning["register"])
        return built

    def stamped(self, month: date, can_format: CanFormat, part: FormatPart, cans: int, reject: Decimal | None) -> None:
        product = cast(CuttingProduct, part.product)  # plan() refuses None
        built = self.plan(product, part.role)
        template, sheet = cast(LayoutTemplate, built.template), cast(LayoutTemplate, built.template).sheet
        for kind, record in (("products", product), ("sheets", sheet), ("templates", template)):
            self.use(kind, record)
        if reject is None:
            reject = product.default_reject_allowance or Decimal(0)
        try:
            needed = quantities(sheet_spec(sheet), built.plan.layout.count, cans, reject,
                                product.cans_per_blank)
        except EngineError as error:
            raise ServiceError.from_engine(error) from error
        sheets = needed["sheets"]
        kind, diameter = product.cut_reference.part_kind, product.diameter
        common: dict[str, Any] = {"part": part.role, "part_kind": kind}

        scrap = _margin_scrap(sheet, sheets)  # bought with the coil (FS §17)
        self.add(month, can_format, rules.NATURE_MATERIAL[lists.base(lists.NATURE, sheet.nature)],
                 (needed["mass_kg"] + scrap) / 1000, part=part.role, sheets=sheets,
                 margin_scrap=scrap / 1000)
        area_m2 = sheets * sheet.area_mm2 / 1_000_000
        for material in rules.COATINGS.get(kind, ()):
            self.add_rated(month, can_format, material, area_m2=area_m2, **common)
        for material in rules.COVER_MATERIALS.get(kind, ()):
            self.add_rated(month, can_format, material, cans=cans, diameter=diameter, **common)
        self.machine_hours(month, can_format, part.role, built, sheet, sheets)

    def bought(self, month: date, can_format: CanFormat, part: FormatPart, cans: int) -> None:
        if part.role == Role.BODY:
            raise _invalid(_("Le corps est toujours découpé sur place."), "sources")
        material = Material.COVER_END if part.role == Role.BOTTOM else Material.COVER_EOE
        diameter = part.diameter or (part.product.diameter if part.product else None)
        pieces = Decimal(ceil(cans * (1 + rules.COVER_ALLOWANCE)))
        self.add(month, can_format, material, pieces, part=part.role, diameter=diameter)

    # --- hours and machine limits ------------------------------------------

    def resource(self, month: date, machine_name: str, kind: str, hours: Decimal, can_format: CanFormat, part: str = "") -> None:
        capacity = (self.calendar["shifts"] * self.calendar["hours_per_shift"]
                    * self.calendar["days_per_month"])
        self.resources.append({
            "month": f"{month:%Y-%m}", "resource": machine_name, "kind": kind,
            "format": can_format.name, "part": part,
            "hours": str(rules.quantize(hours, Decimal("0.1"))),
            "load": str(rules.quantize(hours / capacity, Decimal("0.001")))})

    def machine_hours(self, month: date, can_format: CanFormat, role: str, built: Built, sheet: Sheet, sheets: int) -> None:
        info = built.plan.layout.info
        flan = built.plan.layout.geometry == "rectangle"
        scroll = sheet.profile == sheet.Profile.SCROLL
        width = sheet.mean_width if scroll else sheet.width
        length = sheet.height if scroll else sheet.length
        values = {"width": width, "length": length, "thickness": sheet.thickness}
        for machine in self.machines:
            if machine.kind not in ("shear", "coater", "slitter"):
                continue
            if machine.kind == "slitter" and not flan:
                continue
            checked: dict[str, Any] = values
            if machine.kind == "slitter":
                checked = {**values, "strips": info.get("n"),
                           "blank_height": cast(LayoutTemplate, built.template).product.welding_height}
            failed = rules.outside_limits(machine.kind, machine.limits, checked)
            if failed:
                self.warn("W-MACHINE", machine=machine.name, format=can_format, part=role,
                          limit=", ".join(failed))
            if machine.kind == "coater":
                continue  # limits only: the spec gives no coating-hours formula
            profile = self.profiles.get(machine.pk)
            hours = None
            if profile:
                if machine.kind == "slitter":
                    hours = rules.slit_hours(sheets, info.get("m"), profile.speeds)
                else:
                    hours = rules.shear_hours(sheets, width if scroll else length, profile.speeds)
            if hours is None:
                self.warn("W-MACHINE", machine=machine.name, missing="profile")
                continue
            self.use("profiles", profile)
            self.resource(month, machine.name, machine.kind, hours, can_format, role)

    def line(self, month: date, can_format: CanFormat, cans: int) -> None:
        """Line profile listing the format, else the format's own speed."""
        speed, name = can_format.line_speed, _("Ligne %(f)s") % {"f": can_format}
        for machine in self.machines:
            if machine.kind == "line" and can_format.name in machine.limits.get("formats", []):
                profile = self.profiles.get(machine.pk)
                name = machine.name
                if profile and profile.speeds.get("cans_per_min"):
                    speed = Decimal(str(profile.speeds["cans_per_min"]))
                    self.use("profiles", profile)
                break
        if not speed:
            self.warn("W-MACHINE", format=can_format, missing="line_speed")
            return
        hours = rules.line_hours(cans, speed, self.calendar["efficiency"])
        self.resource(month, str(name), "line", hours, can_format)

    # --- one month and format ----------------------------------------------

    def explode(self, entry: Mapping[str, Any]) -> None:
        month, can_format, cans = entry["month"], entry["can_format"], entry["cans"]
        reference_warnings(True, can_format)
        parts = {p.role: p for p in can_format.parts.select_related(
            "product", "product__cut_reference")}
        three_piece = can_format.type == CanFormat.Type.THREE_PIECE
        roles = [Role.BODY, Role.BOTTOM, Role.TOP] if three_piece else [Role.BODY, Role.TOP]
        missing = [r for r in roles if r not in parts]
        if missing:
            raise _invalid(_("Format incomplet : %(f)s (%(r)s).")
                           % {"f": can_format, "r": ", ".join(missing)}, "can_format")
        for role in roles:
            part = parts[role]
            source = entry["sources"].get(role, part.source)
            if source == STAMPED:
                self.stamped(month, can_format, part, cans, entry["reject"].get(role))
            elif source == BOUGHT:
                self.bought(month, can_format, part, cans)
            else:
                raise _invalid(_("Approvisionnement inconnu."), "sources")
        if three_piece:
            varnish = None
            for material in rules.WELDING:
                if material == Material.THINNER and varnish is None:
                    continue  # already reported with the missing seam varnish
                quantity = self.add_rated(month, can_format, material, cans=cans,
                                          base_kg=varnish or 0)
                if material == Material.SEAM_VARNISH:
                    varnish = quantity
        for material in rules.PACKAGING:
            self.add_rated(month, can_format, material, cans=cans)
        self.line(month, can_format, cans)


def _margin_scrap(sheet: Sheet, sheets: int) -> Decimal:
    """kg cut from the sides of the coil for those sheets (FS §6.6); 0 without margins."""
    if sheet.margin_mode == sheet.MarginMode.NONE or sheet.raw_material is None:
        return Decimal(0)
    scroll = sheet.profile == sheet.Profile.SCROLL
    width, length = ((sheet.height, sheet.mean_width) if scroll
                     else (sheet.width, sheet.length))
    return coil_usage(sheets, sheet.raw_material.width, width, length,
                      sheet.thickness)["scrap_kg"]


def _month_end(month: date) -> date:
    return date(month.year, month.month, monthrange(month.year, month.month)[1])


def _clean_demand(demand: Iterable[Mapping[str, Any]]) -> list[dict[str, Any]]:
    entries, seen = [], set()
    for row in demand:
        month, can_format, cans = row["month"].replace(day=1), row["can_format"], int(row["cans"])
        if cans <= 0:
            raise _invalid(_("La demande doit être positive."))
        if (month, can_format.pk) in seen:  # sheets are rounded per month and format (A-5)
            raise _invalid(_("Une seule ligne par mois et par format."))
        seen.add((month, can_format.pk))
        entries.append({"month": month, "can_format": can_format, "cans": cans,
                        "sources": dict(row.get("sources") or {}),
                        "reject": {k: Decimal(str(v))
                                   for k, v in (row.get("reject") or {}).items()
                                   if v not in (None, "")}})
    if not entries:
        raise _invalid(_("Saisissez au moins une demande."))
    return sorted(entries, key=lambda e: (e["month"], e["can_format"].pk))


@precise
def run_estimate(user: User, *, name: str, demand: Iterable[Mapping[str, Any]], profiles: Iterable[MachineProfile] = (), rates: Iterable[ConsumptionRate] = (), prices: Iterable[UnitPrice] = (), shifts: int = 2,
                 hours_per_shift: Decimal | int = Decimal(7), days_per_month: int = 22, efficiency: Decimal = Decimal("0.800")) -> Estimate:
    """Calculate and store an estimate. `rates`, `prices` and `profiles` pin versions."""
    require(user, "run_estimates")
    calendar: dict[str, Any] = {"shifts": int(shifts), "hours_per_shift": Decimal(str(hours_per_shift)),
                "days_per_month": int(days_per_month), "efficiency": Decimal(str(efficiency))}
    if not (calendar["shifts"] > 0 and calendar["hours_per_shift"] > 0
            and 0 < calendar["days_per_month"] <= 31 and 0 < calendar["efficiency"] <= 1):
        raise _invalid(_("Calendrier de ligne invalide."), "shifts")
    entries = _clean_demand(demand)

    with acting_as(user), transaction.atomic():
        run = _Run(calendar, profiles, rates, prices)
        for entry in entries:
            run.explode(entry)
        if run.partial:
            run.warn("W-PARTIAL")
        estimate = Estimate.objects.create(
            name=name, period_start=entries[0]["month"],
            period_end=_month_end(entries[-1]["month"]),
            demand=[{"month": f"{e['month']:%Y-%m}", "can_format": e["can_format"].pk,
                     "cans": e["cans"], "sources": e["sources"],
                     "reject": {k: str(v) for k, v in e["reject"].items()}} for e in entries],
            versions_used={"engine_version": ENGINE_VERSION, **run.used},
            resources=run.resources, warnings=run.warnings, is_partial=run.partial, **calendar)
        for line in run.lines:  # bulk_create skips signals: set authorship here
            line.estimate, line.created_by = estimate, user
        EstimateLine.objects.bulk_create(run.lines)
    return estimate


def priced_total(estimate: Estimate) -> Decimal:
    """Sum of the priced lines; a partial estimate has unpriced ones."""
    return estimate.lines.aggregate(total=Sum("cost"))["total"] or Decimal("0.00")
