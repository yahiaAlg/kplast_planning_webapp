"""Rates, prices, machines and estimate inputs."""
from __future__ import annotations

from typing import Any
from django.db.models import QuerySet
from typing import TYPE_CHECKING
if TYPE_CHECKING:
    from django_stubs_ext import StrOrPromise
from decimal import Decimal

from django import forms
from django.utils.translation import gettext_lazy as _

from core.forms import BootstrapMixin
from estimation import rules
from estimation.models import ConsumptionRate, Estimate, Machine, MachineProfile, UnitPrice
from refdata.forms import BLANK, NOT_ARCHIVED, BaseForm
from refdata.models import CanFormat, CuttingProduct, FormatPart

CURRENCY = "DZD"  # costs are summed, so one currency only
LIMITS = ("width", "length", "thickness", "blank_height", "strips")
SPEEDS = {"shear": ("cuts_per_min", "m_per_min"),
          "slitter": ("sheets_per_min", "strokes_per_min"), "line": ("cans_per_min",)}


def _number(value: object) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and value >= 0


class _DatedForm(BaseForm):
    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        if "can_format" in self.fields:
            self.offer("can_format", NOT_ARCHIVED)


class ConsumptionRateForm(_DatedForm):
    non_negative_fields = ("value",)
    positive_fields = ("diameter",)

    class Meta:
        model = ConsumptionRate
        fields = ["material", "basis", "can_format", "diameter", "part_kind", "value", "source",
                  "effective_from", "status"]

    def clean(self) -> dict[str, Any]:
        data = super().clean() or self.cleaned_data
        material, basis = data.get("material"), data.get("basis")
        if not material:
            return data
        if material not in rules.BASES:
            self.add_error("material", _("Cette matière n'a pas de taux de consommation."))
            return data
        # A rate the estimator cannot apply would silently give zero or nothing.
        if basis and basis not in rules.BASES[material]:
            self.add_error("basis", _("Base incompatible avec la matière."))
        kind = data.get("part_kind")
        if kind and kind not in rules.part_kinds(material):
            self.add_error("part_kind", _("Pièce incompatible avec la matière."))
        covers = {m for group in rules.COVER_MATERIALS.values() for m in group}
        if data.get("diameter") and material not in covers:
            self.add_error("diameter", _("Le diamètre ne s'applique qu'aux couvercles."))
        return data


class UnitPriceForm(_DatedForm):
    non_negative_fields = ("amount",)
    positive_fields = ("diameter",)

    class Meta:
        model = UnitPrice
        fields = ["material", "diameter", "unit", "amount", "currency", "source",
                  "effective_from", "status"]

    def clean_currency(self) -> str:
        value = self.cleaned_data["currency"].upper()
        if value != CURRENCY:
            raise forms.ValidationError(_("Les prix sont saisis en DZD."))
        return value

    def clean(self) -> dict[str, Any]:
        data = super().clean() or self.cleaned_data
        material, unit = data.get("material"), data.get("unit")
        if material and unit and unit not in rules.price_units(material):
            self.add_error("unit", _("Unité incompatible avec la matière."))
        if data.get("diameter") and material not in rules.BOUGHT_COVERS:
            self.add_error("diameter", _("Le diamètre ne s'applique qu'aux couvercles achetés."))
        return data


class MachineForm(BaseForm):
    class Meta:
        model = Machine
        fields = ["kind", "name", "operation", "limits", "status"]

    def clean_limits(self) -> dict[str, Any]:
        limits = self.cleaned_data["limits"] or {}
        error = forms.ValidationError(
            _('Format attendu : {"width": [min, max]} ; {"formats": ["nom"]} pour une ligne.'))
        if not isinstance(limits, dict):
            raise error
        for key, bounds in limits.items():
            if key == "formats":
                if not (isinstance(bounds, list) and all(isinstance(n, str) for n in bounds)):
                    raise error
                unknown = set(bounds) - set(CanFormat.objects.filter(name__in=bounds)
                                            .values_list("name", flat=True))
                if unknown:
                    raise forms.ValidationError(_("Format inconnu : %(n)s")
                                                % {"n": ", ".join(sorted(unknown))})
            elif not (key in LIMITS and isinstance(bounds, list) and len(bounds) == 2
                      and all(map(_number, bounds)) and bounds[0] <= bounds[1]):
                raise error
        return limits


class MachineProfileForm(BaseForm):
    class Meta:
        model = MachineProfile
        fields = ["machine", "name", "speeds", "unit", "source", "origin", "is_default",
                  "status"]

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.offer("machine", NOT_ARCHIVED)

    def clean(self) -> dict[str, Any]:
        data = super().clean() or self.cleaned_data
        machine, speeds = data.get("machine"), data.get("speeds") or {}
        data["speeds"] = speeds
        if "speeds" in self.errors:
            return data
        if not (isinstance(speeds, dict) and all(map(_number, speeds.values()))):
            self.add_error("speeds", _('Format attendu : {"cuts_per_min": 70}.'))
        elif machine and machine.kind in SPEEDS:
            keys = SPEEDS[machine.kind]
            if set(speeds) != set(keys) or not all(speeds.values()):
                self.add_error("speeds", _("Vitesses positives attendues : %(k)s")
                               % {"k": ", ".join(keys)})
        return data


# --- Estimate -----------------------------------------------------------------

class _VersionChoices(forms.ModelMultipleChoiceField):
    """Labels that tell two versions or scopes of the same record apart."""
    quick_pins = True  # existing versions are picked: a gear, no quick add

    def label_from_instance(self, obj: Any) -> str:
        diameter, since = getattr(obj, "diameter", None), getattr(obj, "effective_from", None)
        return " · ".join(filter(None, (
            str(obj),
            str(getattr(obj, "can_format", None) or ""),
            f"Ø{diameter.normalize():f}" if diameter else "",
            obj.get_part_kind_display() if getattr(obj, "part_kind", "") else "",
            f"{since:%d/%m/%Y}" if since else "",
            f"v{obj.version}",
            str(obj.get_status_display()) if obj.status != obj.Status.ACTIVE else "")))


def _pins(queryset: QuerySet[Any], label: StrOrPromise) -> _VersionChoices:
    """Optional versions to force; otherwise the service picks the one valid per month."""
    return _VersionChoices(queryset.exclude(status=queryset.model.Status.DRAFT),
                           label=label, required=False)


class EstimateForm(BootstrapMixin, forms.ModelForm):
    """Calendar and versions. Not saved directly: services.run_estimate() creates it."""
    profiles = _VersionChoices(
        MachineProfile.objects.filter(status=MachineProfile.Status.ACTIVE)
        .select_related("machine"), label=_("Profils machine"), required=False)
    rates = _pins(ConsumptionRate.objects.select_related("can_format"), _("Versions de taux"))
    prices = _pins(UnitPrice.objects.all(), _("Versions de prix"))

    class Meta:
        model = Estimate
        fields = ["name", "shifts", "hours_per_shift", "days_per_month", "efficiency"]

    def clean(self) -> dict[str, Any]:
        data = super().clean() or self.cleaned_data
        for name, high in (("shifts", 24), ("hours_per_shift", 24), ("days_per_month", 31),
                           ("efficiency", 1)):
            value = data.get(name)
            if value is not None and not 0 < value <= high:
                self.add_error(name, _("Valeur attendue : plus de 0, au plus %(m)s.")
                               % {"m": high})
        shifts, hours = data.get("shifts"), data.get("hours_per_shift")
        if shifts and hours and shifts * hours > 24:
            self.add_error("hours_per_shift", _("Plus de 24 heures par jour."))
        machines = [p.machine_id for p in data.get("profiles") or ()]
        if len(machines) != len(set(machines)):
            self.add_error("profiles", _("Un seul profil par machine."))
        return data

    def inputs(self) -> dict[str, Any]:
        return dict(self.cleaned_data)


def _source(label: StrOrPromise) -> forms.ChoiceField:
    return forms.ChoiceField(label=label, required=False,
                             choices=[("", _("Selon le format"))] + FormatPart.Source.choices)


def _reject(label: StrOrPromise) -> forms.DecimalField:
    return forms.DecimalField(label=label, required=False, min_value=Decimal(0),
                              max_value=Decimal("0.99999"), max_digits=6, decimal_places=5)


class DemandForm(BootstrapMixin, forms.Form):
    quick, quick_gear_only = True, True  # a new format has no parts yet
    month = forms.DateField(label=_("Mois"), input_formats=["%Y-%m"],
                            widget=forms.DateInput(format="%Y-%m"))
    can_format = forms.ModelChoiceField(
        CanFormat.objects.filter(status=CanFormat.Status.ACTIVE), label=_("Format"))
    cans = forms.IntegerField(label=_("Boîtes"), min_value=1, max_value=10**12)
    bottom_source = _source(_("Fond"))
    top_source = _source(_("Couvercle"))
    body_reject = _reject(_("Rebut corps"))
    bottom_reject = _reject(_("Rebut fond"))
    top_reject = _reject(_("Rebut couvercle"))

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        month = self.fields["month"].widget  # the mixin assumes a full date
        month.input_type, month.format = "month", "%Y-%m"

    def row(self) -> dict[str, Any]:
        """One `demand` entry of services.run_estimate()."""
        data, Role = self.cleaned_data, CuttingProduct.Role
        return {
            "month": data["month"], "can_format": data["can_format"], "cans": data["cans"],
            "sources": {r: data[f"{r}_source"] for r in (Role.BOTTOM, Role.TOP)
                        if data[f"{r}_source"]},
            "reject": {r: data[f"{r}_reject"] for r in (Role.BODY, Role.BOTTOM, Role.TOP)
                       if data[f"{r}_reject"] is not None}}


class BaseDemandFormSet(forms.BaseFormSet):
    def clean(self) -> None:
        super().clean()
        if any(self.errors):
            return
        keys = [(f.cleaned_data["month"], f.cleaned_data["can_format"].pk)
                for f in self.forms if f.cleaned_data and f not in self.deleted_forms]
        if len(keys) != len(set(keys)):
            raise forms.ValidationError(_("Une seule ligne par mois et par format."))

    def rows(self) -> list[dict[str, Any]]:
        return [f.row() for f in self.forms
                if f.cleaned_data and f not in self.deleted_forms]


DemandFormSet = forms.formset_factory(
    DemandForm, formset=BaseDemandFormSet, extra=0, min_num=1, validate_min=True,
    max_num=120, validate_max=True, can_delete=True)
