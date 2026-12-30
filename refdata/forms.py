"""Reference maintenance, catalogue filters, PSF and validation register forms.
`version` of a reference row is never edited: signals bump it."""
from __future__ import annotations

from typing import Any, Iterable
from decimal import Decimal
from tablib import Dataset
from django.db.models import Model, Q, QuerySet
from engine import psf
from refdata.models import CatalogueVersion, CuttingProduct, LayoutTemplate, RegisterItem, Sheet, SourceDocument
import csv

import tablib
from django import forms
from django.core.validators import FileExtensionValidator
from django.db.models import Q
from django.utils.translation import gettext_lazy as _

from core.forms import BootstrapMixin
from core.models import ReferenceModel
from engine import psf
from engine.registry import STRATEGIES
from refdata import compatibility, lists
from refdata.models import (CanFormat, CatalogueVersion, Compatibility, CutReference, CuttingProduct,
                            DimensionCode, FormatPart, LayoutTemplate, ListValue, RawMaterial,
                            RegisterItem, Sheet, SourceDocument, Strategy)
from refdata.services import MATERIAL_FIELDS, duplicates
from refdata.specs import product_spec, sheet_spec

BLANK = [("", "---------")]
REQUIRED = _("Ce champ est obligatoire.")


class BaseForm(BootstrapMixin, forms.ModelForm):
    positive_fields: tuple[str, ...] = ()  # must be > 0 when filled
    non_negative_fields: tuple[str, ...] = ()

    def _get_validation_exclusions(self) -> set[str]:  # private Django hook, not in stubs
        # Keep `version` in the unique checks: a duplicate must not reach the database.
        return super()._get_validation_exclusions() - {"version"}  # type: ignore[misc]

    def clean(self) -> dict[str, Any]:
        data = super().clean() or self.cleaned_data
        for name in self.positive_fields:
            if data.get(name) is not None and data[name] <= 0:
                self.add_error(name, _("La valeur doit être positive."))
        for name in self.non_negative_fields:
            if data.get(name) is not None and data[name] < 0:
                self.add_error(name, _("La valeur ne peut pas être négative."))
        return data

    def require_fields(self, names: Iterable[str]) -> None:
        for name in names:
            if self.cleaned_data.get(name) in (None, "") and name not in self.errors:
                self.add_error(name, REQUIRED)

    def offer(self, name: str, condition: Q) -> None:
        """Limit a relation to `condition`, keeping the record's current value."""
        if name not in self.fields:  # read-only admin page
            return
        current = getattr(self.instance, f"{name}_id", None)
        if current:
            condition |= Q(pk=current)
        field: Any = self.fields[name]
        field.queryset = field.queryset.filter(condition).distinct()


def _latest_published() -> CatalogueVersion | None:
    return (CatalogueVersion.objects.filter(published_at__isnull=False)
            .order_by("-number").first())


def _catalogue_condition() -> Q:
    """Codes of the published version; every version while none is published."""
    version = _latest_published()
    return Q(version=version) if version else Q(pk__isnull=False)


def strategy_fits(strategy: str, product: CuttingProduct, sheet: Sheet) -> bool:
    return STRATEGIES[strategy].supports(sheet_spec(sheet), product_spec(product))


NOT_ARCHIVED = ~Q(status=ReferenceModel.Status.ARCHIVED)


class CompatibilityForm(forms.Form):
    """Matrix cells posted as `c-<product pk>-<sheet pk>`; only the posted cells change."""

    def __init__(self, *args: Any, products: list[CuttingProduct], sheets: list[Sheet],
                 **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.pairs = {f"c-{p.pk}-{s.pk}": (p.pk, s.pk) for p in products for s in sheets}

    def clean(self) -> dict[str, Any]:
        valid = {"", *Compatibility.State.values}
        choices = {pair: self.data[name] for name, pair in self.pairs.items() if name in self.data}
        if not set(choices.values()) <= valid:
            raise forms.ValidationError(_("Valeur de compatibilité inconnue."))
        return {"choices": choices}


# --- Catalogue versions and PSF dictionary ----------------------------------

def load_nature(form: Any) -> None:
    if "nature" in form.fields:  # read-only admin page
        current = form.instance.nature if getattr(form, "instance", None) else None
        form.fields["nature"].choices = BLANK + lists.nature_choices(current)
        form.fields["nature"].list_key = lists.NATURE


class CatalogueVersionForm(BaseForm):
    """Publication is a separate action (FR-02), not a field."""

    class Meta:
        model = CatalogueVersion
        fields = ["number", "notes"]
        widgets = {"notes": forms.Textarea(attrs={"rows": 3})}


class _EntryForm(BaseForm):
    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.offer("version", Q(published_at__isnull=True))


class DimensionCodeForm(_EntryForm):
    positive_fields = ("thickness", "first", "second")

    class Meta:
        model = DimensionCode
        fields = ["version", "code", "label", "thickness", "first", "second"]


class CutReferenceForm(_EntryForm):
    class Meta:
        model = CutReference
        fields = ["version", "ref_type", "cut", "label_fr"]


# --- Reference records --------------------------------------------------------

class SourceDocumentForm(BaseForm):
    class Meta:
        model = SourceDocument
        fields = ["number", "title", "revision", "date", "file", "preview", "status"]

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        # Uploads are served from media: no HTML or script-capable formats.
        if "file" in self.fields:
            self.fields["file"].validators.append(
                FileExtensionValidator(["pdf", "png", "jpg", "jpeg"]))


class ListField(forms.ChoiceField):
    """Select of an editable list whose record field keeps the built-in `base` value. Added
    values are posted as `v<pk>`; the option carries its base for the show/hide script."""

    def __init__(self, name: str, **kwargs: Any) -> None:
        self.list_key = name
        self.values: dict[str, Any] = {}
        super().__init__(choices=[], widget=_ShapeSelect, **kwargs)

    def load(self, keep: Any = None, blank: bool = True) -> None:
        self.values = {f"v{v.pk}": v for v in lists.added(self.list_key, keep)}
        self.choices = (BLANK if blank else []) + [
            *lists.BUILT_IN[self.list_key].items(),
            *((key, v.label) for key, v in self.values.items())]
        self.widget.bases = {**{k: k for k in lists.BUILT_IN[self.list_key]},
                             **{k: v.base for k, v in self.values.items()}}


class _ShapeSelect(forms.Select):
    bases: dict[str, str] = {}

    def create_option(self, *args: Any, **kwargs: Any) -> dict[str, Any]:
        option = super().create_option(*args, **kwargs)
        if base := self.bases.get(str(option["value"])):
            option["attrs"]["data-base"] = base
        return option


class ListFieldsMixin:
    """`list_fields`: {form field: record foreign key holding the added value}."""
    list_fields: dict[str, str] = {}

    def load_lists(self) -> None:
        form: Any = self
        for name, link in self.list_fields.items():
            if name not in form.fields:
                continue
            current = getattr(form.instance, f"{link}_id")
            form.fields[name].load(current, blank=True)
            if current:
                form.initial[name] = f"v{current}"

    def read_lists(self, data: dict[str, Any]) -> None:
        """Puts the base in the record's own field and the added value beside it."""
        form: Any = self
        for name, link in self.list_fields.items():
            if name not in data:
                continue
            value = form.fields[name].values.get(data[name])
            if not form.fields[name].disabled:
                setattr(form.instance, link, value)
            if value:
                data[name] = value.base


class SheetForm(ListFieldsMixin, BaseForm):
    list_fields = {"profile": "profile_value", "rolling_direction": "direction_value"}
    nature = forms.ChoiceField(label=_("Nature"), choices=[])
    profile = ListField("profile", label=_("Profil"))
    rolling_direction = ListField("direction", label=_("Sens de laminage"), required=False)
    positive_fields = ("thickness", "width", "length", "height", "mean_width",
                       "bounding_width", "scroll_depth")
    RECT = ("width", "length")
    SCROLL = ("height", "mean_width")

    class Meta:
        model = Sheet
        fields = ["internal_id", "dimension_code", "nature", "grade", "thickness", "profile",
                  "width", "length", "height", "mean_width", "bounding_width", "scroll_depth",
                  "rolling_direction", "source_document", "status"]

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.offer("dimension_code", _catalogue_condition())
        self.offer("source_document", NOT_ARCHIVED)
        load_nature(self)
        self.load_lists()

    def clean(self) -> dict[str, Any]:
        unused: tuple[str, ...]
        data = super().clean() or self.cleaned_data
        self.read_lists(data)
        profile = data.get("profile")
        if profile == Sheet.Profile.RECT:
            self.require_fields(self.RECT)
            unused = (*self.SCROLL, "bounding_width", "scroll_depth")
        elif profile == Sheet.Profile.SCROLL:
            self.require_fields(self.SCROLL)
            unused = self.RECT
            wide, mean = data.get("bounding_width"), data.get("mean_width")
            if wide and mean and wide < mean:
                self.add_error("bounding_width", _("B ne peut pas être inférieure à Ws."))
        else:
            return data
        for name in unused:  # hidden for this profile
            if name in data:
                data[name] = None
        return data


class CuttingProductForm(BaseForm):
    positive_fields = ("diameter", "can_height", "welding_height", "blank_length",
                       "inside_diameter", "blank_diameter", "cans_per_blank")
    non_negative_fields = ("reserve_band", "overlap_info")
    RECTANGLE = ("welding_height", "blank_length")

    class Meta:
        model = CuttingProduct
        fields = ["code", "geometry", "role", "cut_reference", "diameter", "can_height",
                  "welding_height", "blank_length", "inside_diameter", "blank_diameter",
                  "cans_per_blank", "reserve_band", "overlap_info", "default_reject_allowance",
                  "source_document", "status"]

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.offer("cut_reference", _catalogue_condition())
        self.offer("source_document", NOT_ARCHIVED)

    def clean_default_reject_allowance(self) -> Decimal:
        value = self.cleaned_data["default_reject_allowance"]
        if value is not None and not 0 <= value < 1:
            raise forms.ValidationError(_("Saisissez une fraction entre 0 et 1 (0.0125)."))
        return value

    def clean(self) -> dict[str, Any]:
        data = super().clean() or self.cleaned_data
        geometry, cut = data.get("geometry"), data.get("cut_reference")
        rectangle = geometry == CuttingProduct.Geometry.RECTANGLE
        if geometry:
            self.require_fields(self.RECTANGLE if rectangle else ("blank_diameter",))
        if geometry and cut:
            expected = CutReference.RefType.FLAN if rectangle else CutReference.RefType.DISC
            if cut.ref_type != expected:
                self.add_error("cut_reference",
                               _("La référence de coupe ne convient pas à la géométrie."))
        return data


class LayoutTemplateForm(BaseForm):
    positive_fields = ("t1", "t2", "margin_side", "margin_top", "scroll_depth", "n", "m",
                       "columns", "rows", "expected_count")
    non_negative_fields = ("web", "min_edge_clearance")

    class Meta:
        model = LayoutTemplate
        fields = ["product", "sheet", "strategy", "t1", "t2", "web", "margin_side",
                  "margin_top", "min_edge_clearance", "scroll_depth", "n", "m", "columns",
                  "rows", "expected_count", "drawing", "revision", "validation", "status"]

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        for name in ("product", "sheet", "drawing"):
            self.offer(name, NOT_ARCHIVED)

    def compatibility(self) -> dict[str, Any]:
        """Data for the product → sheet → strategy lists. A template is what makes a pair
        compatible, so every pair that physically fits is offered."""
        products = list(self.fields["product"].queryset)  # type: ignore[attr-defined]
        sheets = list(self.fields["sheet"].queryset)  # type: ignore[attr-defined]
        return {
            "products": {str(p.pk): {"geometry": p.geometry, "cans": p.cans_per_blank}
                         for p in products},
            "combos": [[str(p.pk), str(s.pk), code, True] for p in products for s in sheets
                       for code in compatibility.strategies(p, s)],
        }

    def clean(self) -> dict[str, Any]:
        data = super().clean() or self.cleaned_data
        product, sheet = data.get("product"), data.get("sheet")
        strategy = data.get("strategy")
        if product and sheet and strategy:
            if not strategy_fits(strategy, product, sheet):
                self.add_error("strategy", _("Stratégie incompatible avec le produit "
                                             "ou la feuille."))
            elif not compatibility.physically_fits(product, sheet):
                self.add_error("sheet", _("La pièce ne tient pas sur la feuille."))
        if strategy:
            flan = strategy == Strategy.FLAN_GUILLOTINE
            self.require_fields(("t1", "t2") if flan else ("web", "margin_side", "margin_top"))
        if data.get("validation") == LayoutTemplate.Validation.DRAWING:
            self.require_fields(("drawing", "expected_count"))
        return data


class CanFormatForm(BaseForm):
    positive_fields = ("line_speed",)

    class Meta:
        model = CanFormat
        fields = ["name", "type", "line_speed", "status"]


class FormatPartForm(BaseForm):
    positive_fields = ("diameter",)

    class Meta:
        model = FormatPart
        fields = ["role", "product", "source", "diameter"]

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        if "role" in self.fields:
            self.fields["role"].choices = BLANK + [  # type: ignore[attr-defined]
                c for c in CuttingProduct.Role.choices if c[0] != CuttingProduct.Role.TAB]
        self.offer("product", NOT_ARCHIVED)

    def clean(self) -> dict[str, Any]:
        data = super().clean() or self.cleaned_data
        role, source, product = data.get("role"), data.get("source"), data.get("product")
        if source == FormatPart.Source.STAMPED:
            self.require_fields(("product",))
        if role == CuttingProduct.Role.BODY and source == FormatPart.Source.BOUGHT:
            self.add_error("source", _("Le corps est toujours découpé sur place."))
        if product and role and product.role != role:
            self.add_error("product", _("Le produit ne correspond pas à ce rôle."))
        if (source == FormatPart.Source.BOUGHT and role != CuttingProduct.Role.BODY
                and not (data.get("diameter") or (product and product.diameter))):
            self.add_error("diameter", _("Indiquez le diamètre pour valoriser la pièce."))
        return data


class BaseFormatPartFormSet(forms.BaseInlineFormSet):
    def clean(self) -> None:
        super().clean()
        if any(self.errors):
            return
        roles = [f.cleaned_data["role"] for f in self.forms
                 if f.cleaned_data.get("role") and not f.cleaned_data.get("DELETE")]
        if len(roles) != len(set(roles)):
            raise forms.ValidationError(_("Une seule pièce par rôle."))
        two_piece = self.instance.type == CanFormat.Type.TWO_PIECE
        if two_piece and CuttingProduct.Role.BOTTOM in roles:
            raise forms.ValidationError(_("Un format 2 pièces n'a pas de fond séparé."))
        needed = {CuttingProduct.Role.BODY, CuttingProduct.Role.TOP}
        if not two_piece:
            needed.add(CuttingProduct.Role.BOTTOM)
        if self.instance.status == CanFormat.Status.ACTIVE and not needed <= set(roles):
            raise forms.ValidationError(_("Un format actif doit avoir toutes ses pièces."))


FormatPartFormSet = forms.inlineformset_factory(
    CanFormat, FormatPart, form=FormatPartForm, formset=BaseFormatPartFormSet,
    extra=3, max_num=3, validate_max=True)


# --- Value lists (update 3.4) -------------------------------------------------

class ListValueForm(BootstrapMixin, forms.ModelForm):
    """One form per list. A used value keeps its code and calculation."""
    base = forms.ChoiceField(label=_("Calculé comme"))

    class Meta:
        model = ListValue
        fields = ["code", "label", "base", "order"]

    def __init__(self, *args: Any, name: str, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.instance.list = self.name = name
        self.fields["base"].choices = list(lists.BUILT_IN[name].items())  # type: ignore[attr-defined]
        if name == lists.NATURE:
            self.fields["code"].label = _("Chiffre PSF")
            self.fields["code"].help_text = _("Un chiffre de 3 à 9, 4e position du code PSF.")
            self.fields["base"].label = _("Taux, prix et ordre comme")
        else:
            self.fields["code"].help_text = _("10 caractères au plus.")
            self.fields["base"].help_text = _("Forme ou sens réellement calculé.")
        if self.instance.pk and self.instance.used_by():
            self.fields["code"].disabled = self.fields["base"].disabled = True

    def clean_code(self) -> str:
        code = self.cleaned_data["code"].strip().lower()
        if self.name == lists.NATURE and code not in set("3456789"):
            raise forms.ValidationError(_("Saisissez un chiffre de 3 à 9."))
        if code in lists.BUILT_IN[self.name] or ListValue.objects.filter(
                list=self.name, code=code).exclude(pk=self.instance.pk).exists():
            raise forms.ValidationError(_("Ce code existe déjà."))
        return code

    def clean_label(self) -> str:
        label = self.cleaned_data["label"].strip()
        built_in = {str(v).casefold() for v in lists.BUILT_IN[self.name].values()}
        if label.casefold() in built_in or ListValue.objects.filter(
                list=self.name, label__iexact=label).exclude(pk=self.instance.pk).exists():
            raise forms.ValidationError(_("Ce libellé existe déjà."))
        return label


# --- Validation register (FR-14) ---------------------------------------------

class RegisterItemForm(BaseForm):
    class Meta:
        model = RegisterItem
        fields = ["ref", "source", "location", "original", "conflicting", "impact", "applied",
                  "decision", "status", "sheets", "products"]
        widgets = {name: forms.Textarea(attrs={"rows": 2}) for name in
                   ("original", "conflicting", "impact", "applied", "decision")}


# --- Catalogue filters (GET) --------------------------------------------------

class CatalogueFilterForm(BootstrapMixin, forms.Form):
    """Requirements §12: nature, geometry, status, version. Each list uses what applies."""
    nature = forms.ChoiceField(label=_("Nature"), required=False,
                               choices=lambda: BLANK + lists.nature_choices())
    geometry = forms.ChoiceField(label=_("Géométrie"), required=False,
                                 choices=BLANK + CuttingProduct.Geometry.choices)
    status = forms.ChoiceField(label=_("Statut"), required=False,
                               choices=BLANK + ReferenceModel.Status.choices)
    version = forms.IntegerField(label=_("Version"), min_value=1, required=False)

    def apply(self, queryset: QuerySet[Any]) -> QuerySet[Any]:
        if not self.is_valid():
            return queryset
        fields = {f.name: f for f in queryset.model._meta.get_fields()}
        for name, value in self.cleaned_data.items():
            if value in (None, "") or name not in fields:
                continue
            # Dictionary rows point to a catalogue version; records carry a number.
            lookup = "version__number" if name == "version" and fields[name].is_relation else name
            queryset = queryset.filter(**{lookup: value})
        return queryset


# --- Article code import (FS §5.5) --------------------------------------------

class ArticleCodeImportForm(BootstrapMixin, forms.Form):
    """CSV with a `code` column and optional `sheet` (identifier) and `product` (code)."""
    COLUMNS = ("code", "sheet", "product")
    MAX_BYTES, MAX_ROWS = 1_000_000, 5000

    file = forms.FileField(label=_("Fichier CSV"),
                           validators=[FileExtensionValidator(["csv"])])

    def clean_file(self) -> Dataset:
        """A tablib Dataset: line, code, sheet, product."""
        upload = self.cleaned_data["file"]
        if upload.size > self.MAX_BYTES:
            raise forms.ValidationError(_("Fichier trop volumineux (1 Mo au plus)."))
        try:
            lines = upload.read().decode("utf-8-sig").splitlines()
        except UnicodeDecodeError:
            raise forms.ValidationError(_("Enregistrez le fichier en « CSV UTF-8 ».")) from None
        delimiter = ";" if lines and ";" in lines[0] else ","
        reader = csv.reader(lines, delimiter=delimiter)
        try:
            header = [name.strip().lower() for name in next(reader, [])]
            if "code" not in header:
                raise forms.ValidationError(_("Colonne « code » absente."))
            dataset = tablib.Dataset(headers=("line", *self.COLUMNS))
            for cells in reader:
                row = {name: cell.strip() for name, cell in zip(header, cells)}
                if not any(row.values()):
                    continue
                if len(dataset) == self.MAX_ROWS:
                    raise forms.ValidationError(_("5000 lignes au plus."))
                dataset.append((reader.line_num, *(row.get(n, "") for n in self.COLUMNS)))
        except csv.Error:
            raise forms.ValidationError(_("Fichier CSV illisible.")) from None
        if not len(dataset):
            raise forms.ValidationError(_("Le fichier ne contient aucun code."))
        return dataset


# --- PSF builder and parser (FR-13) -------------------------------------------

class _PsfTargetForm(BootstrapMixin, forms.Form):
    """Optional records the code is checked against."""
    quick, quick_gear_only = True, True  # a query: nothing to create here
    sheet = forms.ModelChoiceField(Sheet.objects.select_related("dimension_code"),
                                   label=_("Feuille"), required=False)
    product = forms.ModelChoiceField(CuttingProduct.objects.select_related("cut_reference"),
                                     label=_("Produit"), required=False)

    def clean(self) -> dict[str, Any]:
        data = super().clean() or self.cleaned_data
        product, sheet = data.get("product"), data.get("sheet")
        if product and sheet and compatibility.is_blocked(product, sheet):
            self.add_error("product", compatibility.BLOCKED_MESSAGE)
        return data


class PsfGenerateForm(_PsfTargetForm):
    """Choices come from the published catalogue passed in (BR-03)."""
    dimension = forms.ChoiceField(label=_("Dimension"), required=False)
    nature = forms.ChoiceField(label=_("Nature"),
                               choices=lambda: list(lists.psf_natures().items()))
    ref_type = forms.ChoiceField(label=_("Type"), choices=list(psf.REF_TYPES.items()))
    cut = forms.ChoiceField(label=_("Référence de coupe"))
    execution = forms.ChoiceField(label=_("Exécution"), choices=list(psf.EXECUTIONS.items()))

    def __init__(self, *args: Any, catalogue: psf.Catalogue | None, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        dimensions = catalogue.dimensions if catalogue else {}
        cuts = catalogue.cuts if catalogue else {}
        self.fields["dimension"].choices = BLANK + [  # type: ignore[attr-defined]
            (code, f"{code} — {label}") for code, label in sorted(dimensions.items())]
        self.fields["cut"].choices = BLANK + [  # type: ignore[attr-defined]
            (cut, f"{cut} — {label}") for cut, (_type, label) in sorted(cuts.items())]


class PsfParseForm(_PsfTargetForm):
    code = forms.CharField(label=_("Code PSF"), max_length=20)

    def clean_code(self) -> str:
        return self.cleaned_data["code"].strip().upper()

    field_order = ["code", "sheet", "product"]


# --- Raw material articles (FS §6.3) ------------------------------------------

class _TypedLength(forms.DecimalField):
    """Typed with a decimal comma or point, so not a browser number box."""

    def to_python(self, value: Any) -> Decimal | None:  # type: ignore[override]  # stubs: int
        return super().to_python(value.replace(",", ".") if isinstance(value, str) else value)


def _filter_length(label: Any) -> forms.DecimalField:
    return _TypedLength(label=label, required=False, min_value=0, max_digits=9, decimal_places=3,
                        widget=forms.TextInput(attrs={"inputmode": "decimal"}))


class MaterialFilterForm(BootstrapMixin, forms.Form):
    """Narrows an article list; also step 1 of the guided order (FS §10.1)."""
    supply_form = forms.ChoiceField(label=_("Forme"), required=False,
                                    choices=[("", "—"), *RawMaterial.SupplyForm.choices])
    nature = forms.ChoiceField(label=_("Type d'acier"), required=False,
                               choices=lambda: [("", "—"), *lists.nature_choices()])
    thickness = _filter_length(_("Épaisseur"))
    width = _filter_length(_("Largeur"))

    def apply(self, queryset: QuerySet[RawMaterial]) -> QuerySet[RawMaterial]:
        self.is_valid()  # an invalid value filters nothing
        values = getattr(self, "cleaned_data", {})
        return queryset.filter(**{k: v for k, v in values.items()
                                  if k != "q" and v not in (None, "")})


class MaterialListFilterForm(MaterialFilterForm):
    q = forms.CharField(label=_("Recherche"), required=False)
    status = forms.ChoiceField(label=_("Statut"), required=False,
                               choices=[("", "—"), *RawMaterial.Status.choices])

    def apply(self, queryset: QuerySet[RawMaterial]) -> QuerySet[RawMaterial]:
        queryset = super().apply(queryset)
        if q := getattr(self, "cleaned_data", {}).get("q"):
            queryset = queryset.filter(Q(designation__icontains=q) | Q(article_code__icontains=q)
                                       | Q(description__icontains=q))
        return queryset


class RawMaterialForm(ListFieldsMixin, BaseForm):
    """Fields follow the supply form: a coil drops the bundle fields. The designation is
    generated. An article with sheets keeps its steel and size. `duplicate` is the existing
    article to show before `confirm_duplicate` is accepted."""
    FIXED = ("supply_form", "nature", "thickness", "width", "sheet_length", "profile",
             "scroll_depth")
    IDENTITY = {"supply_form", "nature", "grade", "thickness", "width", "sheet_length"}

    list_fields = {"profile": "profile_value"}
    confirm_duplicate = forms.BooleanField(label=_("Créer malgré un article identique"),
                                           required=False)
    nature = forms.ChoiceField(label=_("Type d'acier"), choices=[])
    profile = ListField("profile", label=_("Profil"), required=False)

    class Meta:
        model = RawMaterial
        fields = ["supply_form", "article_code", "description", "nature", "grade", "thickness",
                  "width", "sheet_length", "profile", "scroll_depth", "sheets_per_bundle",
                  "declared_count", "declared_product", "hs_code"]

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        assert set(RawMaterialForm.Meta.fields) == MATERIAL_FIELDS
        self.duplicate: RawMaterial | None = None
        self.offer("declared_product", NOT_ARCHIVED)
        load_nature(self)
        self.load_lists()
        if self.instance.pk and self.instance.sheets.exists():
            for name in self.FIXED:
                if name in self.fields:  # read-only admin page
                    self.fields[name].disabled = True

    def clean(self) -> dict[str, Any]:
        data = super().clean()
        self.read_lists(data)
        if data.get("supply_form") == RawMaterial.SupplyForm.COIL:
            self.instance.profile_value = None
            for name in RawMaterial.BUNDLE_FIELDS:
                data[name] = "" if name == "profile" else None
        elif data.get("profile") == Sheet.Profile.RECT:
            data["scroll_depth"] = None
        code = (data.get("article_code") or "").strip()
        if code and RawMaterial.objects.filter(article_code=code).exclude(
                pk=self.instance.pk).exists():
            self.add_error("article_code", _("Ce code article existe déjà."))
        return data

    def _post_clean(self) -> None:  # the instance holds the typed values only after this
        super()._post_clean()  # type: ignore[misc]
        if self.errors or (self.instance.pk and not self.IDENTITY & set(self.changed_data)):
            return
        self.duplicate = duplicates(self.instance).first()
        if self.duplicate and not self.cleaned_data.get("confirm_duplicate"):
            self.add_error(None, _("Un article identique existe déjà : %s. "
                                   "Confirmez pour en créer un autre.") % self.duplicate)
