"""Calculation inputs, workflow transitions and job filters. Roles and states are checked
by cutting.services; these forms validate input only."""
from __future__ import annotations

from typing import Any, Mapping
from django.db.models import QuerySet
from cutting.models import CuttingJob, PlanRevision
from decimal import Decimal

from django import forms
from django.db.models import Q
from django.utils.translation import gettext_lazy as _

from core.forms import BootstrapMixin
from cutting.codecheck import FIELDS
from cutting.entries import OVERRIDES
from cutting.models import Approval, CuttingJob
from refdata import compatibility, workbook
from refdata.forms import BLANK, NOT_ARCHIVED, REQUIRED, strategy_fits
from refdata.models import (CuttingProduct, FormerCode, LayoutTemplate, LayoutVariant, PsfEntry, RawMaterial,
                            Sheet, Strategy)

ACTIVE = Q(status=CuttingProduct.Status.ACTIVE)
INCOMPATIBLE = _("Stratégie incompatible avec le produit ou la feuille.")


def _quantity(required: bool = True) -> forms.IntegerField:
    return forms.IntegerField(label=_("Quantité"), min_value=1, max_value=10**12,
                              required=required)


def _allowance() -> forms.DecimalField:
    return forms.DecimalField(label=_("Taux de rebut"), required=False, min_value=Decimal(0),
                              max_value=Decimal("0.99999"), max_digits=6, decimal_places=5)


def _refuse_blocked(form: forms.Form, field: str, product: Any, sheet: Any) -> None:
    if product and sheet and compatibility.is_blocked(product, sheet):
        form.add_error(field, compatibility.BLOCKED_MESSAGE)


def _default_allowance(data: dict[str, Any]) -> None:
    """Blank means the product's manufacturing-standard value, else 0 (FS §9.1)."""
    if data.get("reject_allowance") is None and data.get("product"):
        data["reject_allowance"] = data["product"].default_reject_allowance or Decimal(0)


# --- Stateless calculation (POST calc/preview|compare/) -----------------------

class CompareForm(BootstrapMixin, forms.Form):
    """Records are addressed by code, as in requirements §12. Drafts are allowed."""
    product_id = forms.ModelChoiceField(
        CuttingProduct.objects.filter(NOT_ARCHIVED).select_related("cut_reference"),
        label=_("Produit"), to_field_name="code")
    sheet_id = forms.ModelChoiceField(
        Sheet.objects.filter(NOT_ARCHIVED).select_related("dimension_code"),
        label=_("Feuille"), to_field_name="internal_id")
    quantity = _quantity(required=False)
    reject_allowance = _allowance()
    unit = forms.ChoiceField(label=_("Unité"), choices=CuttingJob.Unit.choices, required=False)

    def clean(self) -> dict[str, Any]:
        data = super().clean() or self.cleaned_data
        _refuse_blocked(self, "sheet_id", data.get("product_id"), data.get("sheet_id"))
        data["product"] = data.get("product_id")
        _default_allowance(data)
        data["unit"] = data.get("unit") or CuttingJob.Unit.BLANKS
        return data

    def inputs(self) -> dict[str, Any]:
        """Keyword arguments of planning.compare_layouts()."""
        data = self.cleaned_data
        return {"product": data["product_id"], "sheet": data["sheet_id"],
                "quantity": data["quantity"], "reject": data["reject_allowance"] or 0,
                "unit": data["unit"]}


class PreviewForm(CompareForm):
    strategy = forms.ChoiceField(label=_("Stratégie"), choices=Strategy.choices)

    def clean(self) -> dict[str, Any]:
        data = super().clean() or self.cleaned_data
        product, sheet, strategy = (data.get(n) for n in ("product_id", "sheet_id", "strategy"))
        if product and sheet and strategy and not strategy_fits(strategy, product, sheet):
            self.add_error("strategy", INCOMPATIBLE)
        return data

    def inputs(self) -> dict[str, Any]:
        """Keyword arguments of planning.preview()."""
        return {**super().inputs(), "strategy": self.cleaned_data["strategy"]}


# --- Jobs ---------------------------------------------------------------------

class LockForm(BootstrapMixin, forms.Form):
    """Optimistic lock carried by every transition (calculate, submit, release)."""
    lock_version = forms.IntegerField(min_value=0, widget=forms.HiddenInput)


class _JobInputsForm(LockForm):
    quick, quick_gear_only = True, True  # only templated pairs are offered
    product = forms.ModelChoiceField(CuttingProduct.objects.filter(ACTIVE), label=_("Produit"))
    sheet = forms.ModelChoiceField(Sheet.objects.filter(ACTIVE), label=_("Feuille"))
    strategy = forms.ChoiceField(label=_("Stratégie"), choices=BLANK + Strategy.choices)
    quantity = _quantity()
    reject_allowance = _allowance()

    def clean(self) -> dict[str, Any]:
        data = super().clean() or self.cleaned_data
        product, sheet, strategy = (data.get(n) for n in ("product", "sheet", "strategy"))
        if product and sheet and strategy and not strategy_fits(strategy, product, sheet):
            self.add_error("strategy", INCOMPATIBLE)
        _refuse_blocked(self, "sheet", product, sheet)
        _default_allowance(data)
        return data

    def compatibility(self) -> dict[str, Any]:
        """Data for the cascading lists: pairs with an active layout template that the matrix
        does not block, each strategy flagged when a template covers it exactly."""
        templated = set(LayoutTemplate.objects.filter(status=LayoutTemplate.Status.ACTIVE)
                        .values_list("product_id", "sheet_id", "strategy"))
        usable = {key[:2] for key in templated} - compatibility.blocked_pairs()
        products = list(self.fields["product"].queryset)  # type: ignore[attr-defined]
        sheets = list(self.fields["sheet"].queryset)  # type: ignore[attr-defined]
        return {
            "products": {str(p.pk): {"geometry": p.geometry, "cans": p.cans_per_blank,
                                  "sheet": next((str(s.pk) for s in sheets
                                                 if s.internal_id == workbook.sheet_of(p.code)), "")}
                         for p in products},
            "combos": [[str(p.pk), str(s.pk), code, (p.pk, s.pk, code) in templated]
                       for p in products for s in sheets if (p.pk, s.pk) in usable
                       for code in compatibility.strategies(p, s)],
        }

    def changes(self) -> dict[str, Any]:
        """Keyword arguments of services.update_inputs() and revise()."""
        names = ("product", "sheet", "strategy", "quantity", "reject_allowance")
        return {name: self.cleaned_data[name] for name in names}


class JobEditForm(_JobInputsForm):
    """Edit or revise. Pass `revision` (the current one); the unit is fixed at creation."""

    def __init__(self, *args: Any, revision: PlanRevision, **kwargs: Any) -> None:
        kwargs.setdefault("initial", {
            "product": revision.product_id, "sheet": revision.sheet_id,
            "strategy": revision.strategy, "quantity": revision.quantity,
            "reject_allowance": revision.reject_allowance,
            "lock_version": revision.job.lock_version})
        super().__init__(*args, **kwargs)
        self.fields["product"].queryset = CuttingProduct.objects.filter(  # type: ignore[attr-defined]
            ACTIVE | Q(pk=revision.product_id))
        self.fields["sheet"].queryset = Sheet.objects.filter(ACTIVE | Q(pk=revision.sheet_id))  # type: ignore[attr-defined]


class JobCreateForm(_JobInputsForm):
    lock_version = None  # type: ignore[assignment]  # nothing to lock yet
    unit = forms.ChoiceField(label=_("Unité"), choices=CuttingJob.Unit.choices,
                             initial=CuttingJob.Unit.BLANKS)

    def inputs(self) -> dict[str, Any]:
        """Keyword arguments of services.create_job()."""
        return {**self.changes(), "unit": self.cleaned_data["unit"]}


class QuantityForm(BootstrapMixin, forms.Form):
    """Wizard step 4 (FS §10.1)."""
    quantity = _quantity()
    unit = forms.ChoiceField(label=_("Unité"), choices=CuttingJob.Unit.choices,
                             initial=CuttingJob.Unit.BLANKS)
    reject_allowance = _allowance()


class BundleForm(BootstrapMixin, forms.Form):
    """Pieces per sheet of a bundle (FS §6.5): a declared count, or an estimate from a saved
    entry or a PSF code. `candidates` lists the entries sharing a code."""
    DECLARED, ESTIMATE = "declared", "estimate"

    mode = forms.ChoiceField(label=_("Mode"), choices=[
        (DECLARED, _("Nombre déclaré")), (ESTIMATE, _("Estimation par codification"))])
    declared_count = forms.IntegerField(label=_("Pièces par feuille déclarées"), min_value=1,
                                        max_value=10**9, required=False)
    code = forms.CharField(label=_("Code PSF"), max_length=9, required=False)
    entry = forms.ModelChoiceField(
        PsfEntry.objects.exclude(status=PsfEntry.Status.ARCHIVED).select_related(
            "sheet", "template__sheet", "product__cut_reference"),
        label=_("Entrée enregistrée"), required=False)
    quantity = _quantity(required=False)
    unit = forms.ChoiceField(label=_("Unité"), choices=CuttingJob.Unit.choices, required=False)
    reject_allowance = _allowance()

    def clean(self) -> dict[str, Any]:
        data = super().clean() or self.cleaned_data
        self.candidates: list[PsfEntry] = []
        data["unit"] = data.get("unit") or CuttingJob.Unit.CANS
        if data.get("mode") == self.DECLARED:
            for name in ("declared_count", "quantity"):
                if not data.get(name) and name not in self.errors:
                    self.add_error(name, REQUIRED)
        elif data.get("mode") == self.ESTIMATE and not data.get("entry"):
            code = (data.get("code") or "").strip().upper()
            if not code:
                self.add_error("code", REQUIRED)
                return data
            # A former code stays valid (FS §5.9).
            found = list(self.fields["entry"].queryset.filter(  # type: ignore[attr-defined]
                Q(article_code=code) | Q(former_codes__code=code)).distinct())
            if not found:
                self.add_error("code", _("Aucune entrée enregistrée pour ce code."))
            elif len(found) > 1:
                self.candidates = found
                self.add_error("entry", _("Plusieurs entrées portent ce code : choisissez."))
            else:
                data["entry"] = found[0]
        return data


class NewEntryForm(BootstrapMixin, forms.Form):
    """Confirmation of a new codification (FS §10.2, BR-19): the box, and each of `values`
    typed again (`retype_<field>`)."""
    checked = forms.BooleanField(
        label=_("J'ai vérifié ces valeurs sur la fiche technique ou le plan"))

    def __init__(self, *args: Any, values: Mapping[str, Any],
                 labels: Mapping[str, Any] | None = None, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.values = {f"retype_{name}": value for name, value in values.items()}
        for name, value in values.items():
            field = forms.DecimalField(label=str((labels or {}).get(name) or FIELDS[name]), max_digits=9, decimal_places=3)
            field.widget.attrs.update({"class": "form-control", "autocomplete": "off"})
            self.fields[f"retype_{name}"] = field

    def clean(self) -> dict[str, Any]:
        data = super().clean() or self.cleaned_data
        for name, value in self.values.items():
            if name in data and data[name] != value:
                self.add_error(name, _("Cette valeur diffère de la saisie de l'étape 2."))
        return data


def _reason_field(required: bool) -> forms.CharField:
    return forms.CharField(label=_("Motif"), required=required, max_length=1000,
                           widget=forms.Textarea(attrs={"rows": 3}))


class ApprovalForm(LockForm):
    reason = _reason_field(required=False)


class ReasonForm(LockForm):
    """Reject and cancel: a reason is mandatory."""
    reason = _reason_field(required=True)


class TrialForm(LockForm):
    decision = forms.ChoiceField(label=_("Décision"), choices=Approval.Decision.choices)
    reason = _reason_field(required=False)

    def clean(self) -> dict[str, Any]:
        data = super().clean() or self.cleaned_data
        if data.get("decision") == Approval.Decision.REJECTED and not data.get("reason"):
            self.add_error("reason", REQUIRED)
        return data

    @property
    def approve(self) -> bool:
        return self.cleaned_data["decision"] == Approval.Decision.APPROVED


class ExecutionForm(LockForm):
    sheets_cut = forms.IntegerField(label=_("Feuilles coupées"), min_value=0, max_value=10**9)
    blanks_good = forms.IntegerField(label=_("Flans bons"), min_value=0, max_value=10**12)
    blanks_rejected = forms.IntegerField(label=_("Flans rebutés"), min_value=0,
                                         max_value=10**12, required=False)
    note = forms.CharField(label=_("Observation"), required=False, max_length=1000,
                           widget=forms.Textarea(attrs={"rows": 2}))

    def record(self) -> dict[str, Any]:
        """Keyword arguments of services.record_execution()."""
        data = {k: v for k, v in self.cleaned_data.items() if k != "lock_version"}
        data["blanks_rejected"] = data["blanks_rejected"] or 0
        return data


class JobFilterForm(BootstrapMixin, forms.Form):
    number = forms.CharField(label=_("Numéro"), required=False, max_length=14)
    status = forms.ChoiceField(label=_("Statut"), required=False,
                               choices=BLANK + CuttingJob.Status.choices)

    def apply(self, queryset: QuerySet[CuttingJob]) -> QuerySet[CuttingJob]:
        if not self.is_valid():
            return queryset
        if self.cleaned_data["number"]:
            queryset = queryset.filter(number__icontains=self.cleaned_data["number"])
        if self.cleaned_data["status"]:
            queryset = queryset.filter(status=self.cleaned_data["status"])
        return queryset


def _size(label: Any) -> forms.DecimalField:
    return forms.DecimalField(label=label, required=False, min_value=0, max_digits=9,
                              decimal_places=3)


class EntryFilterForm(BootstrapMixin, forms.Form):
    """Search of the saved entries (FS §5.6). `q` also finds former codes. The raw material is
    the entry's own article or one it has a layout variant on. Archived entries are listed only
    when that status is asked for."""
    q = forms.CharField(label=_("Code ou désignation"), required=False)
    diameter = _size(_("Diamètre"))
    can_height = _size(_("Hauteur boîte"))
    material = forms.ModelChoiceField(RawMaterial.objects.all(), label=_("Matière première"),
                                      required=False)
    status = forms.ChoiceField(label=_("Statut"), required=False,
                               choices=BLANK + PsfEntry.Status.choices)

    def apply(self, queryset: QuerySet[PsfEntry]) -> QuerySet[PsfEntry]:
        self.is_valid()  # an invalid value filters nothing
        data = getattr(self, "cleaned_data", {})
        if status := data.get("status"):
            queryset = queryset.filter(status=status)
        else:
            queryset = queryset.exclude(status=PsfEntry.Status.ARCHIVED)
        if q := data.get("q"):
            former = FormerCode.objects.filter(code__icontains=q).values("entry")
            queryset = queryset.filter(Q(article_code__icontains=q) | Q(designation__icontains=q)
                                       | Q(pk__in=former))
        for name in ("diameter", "can_height"):
            if data.get(name) is not None:
                queryset = queryset.filter(**{f"product__{name}": data[name]})
        if material := data.get("material"):
            variants = LayoutVariant.objects.filter(raw_material=material).values("entry")
            queryset = queryset.filter(Q(sheet__raw_material=material) | Q(pk__in=variants))
        return queryset


class VariantForm(BootstrapMixin, forms.Form):
    """Technical parameters of a layout variant (FS §6.5); an empty one keeps the entry's.
    `confirmed` is the popup's answer (BR-19)."""
    NAMES = ("t1", "t2", "web", "margin_side", "margin_top", "min_edge_clearance", "scroll_depth")
    MAY_BE_ZERO = ("web", "min_edge_clearance")
    REQUIRE_PARAM = True

    confirmed = forms.BooleanField(label=_("Je confirme cette variante"), required=False)

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        assert set(self.NAMES) == OVERRIDES
        for name in self.NAMES:
            label = LayoutTemplate._meta.get_field(name).verbose_name  # type: ignore[union-attr]
            field = _size(label)
            field.widget.attrs.update({"class": "form-control", "data-unit": "mm"})
            self.fields[name] = field
        self.order_fields((*self.NAMES, "confirmed"))

    def clean(self) -> dict[str, Any]:
        data = super().clean() or {}
        for name in self.NAMES:
            if data.get(name) == 0 and name not in self.MAY_BE_ZERO:
                self.add_error(name, _("La valeur doit être positive."))
        if self.REQUIRE_PARAM and not self.errors and not self.params():
            self.add_error(None, _("Saisissez au moins un paramètre."))
        return data

    def params(self) -> dict[str, Decimal]:
        return {name: self.cleaned_data[name] for name in self.NAMES
                if self.cleaned_data.get(name) is not None}


class CorrectionForm(VariantForm):
    """Layout of a corrected entry (FS §5.6), posted with the dimensions of wizard step 2; an
    empty parameter keeps the entry's."""
    REQUIRE_PARAM = False

    strategy = forms.ChoiceField(label=_("Stratégie"), required=False,
                                 choices=BLANK + Strategy.choices)

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.fields["confirmed"].label = _("Je confirme cette correction")
        self.fields["strategy"].widget.attrs["class"] = "form-select"
        self.order_fields(("strategy", *self.NAMES, "confirmed"))

