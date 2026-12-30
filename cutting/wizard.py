"""Guided production order, FS §10.1 and the bundle count of §6.5. State is kept in the session;
nothing is saved in the database before the order is confirmed.

Templates to write later:
  cutting/wizard_typed.html       "Saisir les dimensions": form, error, candidates
                                  (entries.Source: POST the form again with `material`),
                                  add (supply form -> URL of the new article, filled in)
  cutting/wizard_material.html    step, form, filter_form (GET)
  cutting/wizard_dimensions.html  step, form, material, sheet (bundle: read-only size, else None)
  cutting/wizard_check.html       step, result (engine.match.CheckResult), entry, material,
                                  order_material (article the entry would be cut from),
                                  notices (grade, band, overlap), can_keep, error,
                                  report (its wording, cutting.codecheck).
                                  POST `action`=use (with `entry`=id) or keep
  cutting/wizard_quantity.html    step, form, entry (saved one, or None). Only once calculated:
                                  plan, snapshot, svg, legend, explain, execution, and
                                  proposal (new entry only, else None)
  cutting/wizard_confirm.html     step, summary, plan, proposal, error. POST `shown`. For a
                                  new entry, a modal that an outside click cannot close:
                                  typed (every value), closest (entry or None), differences,
                                  check_form (POST too), and a default "correct" button back
                                  to step 2
  cutting/wizard_bundle.html      form (GET), material, sheet, candidates, count (or None);
                                  `count.can_order`: POST wizard/entry/<pk>/ with `material`
"""
from __future__ import annotations

from collections.abc import Mapping
from decimal import Decimal
from typing import Any, cast
from urllib.parse import urlencode

from django import forms
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.db.models import QuerySet
from django.http import Http404, HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.safestring import mark_safe
from django.utils.translation import gettext_lazy as _
from django.views.decorators.http import require_GET, require_http_methods, require_POST

from core.errors import ServiceError
from core.forms import BootstrapMixin
from core.http import require_capability
from core.views import save_display_mode
from cutting import codecheck, entries
from cutting.display import LABELS, convert, is_simple, simple_view
from cutting.drawing import dimension_legend, render_svg
from cutting.explain import explain
from cutting.forms import BundleForm, NewEntryForm, QuantityForm
from cutting.planning import estimate_on
from cutting.reports import code_label
from engine import match, psf
from engine.balance import count_check, quantities
from engine.defaults import CANS_PER_BLANK, RESERVE_BAND, WELD_OVERLAP
from engine.numbers import ceil
from refdata import lists
from refdata.forms import MaterialFilterForm, TypedLength
from refdata.models import PsfEntry, RawMaterial, Sheet
from refdata.specs import sheet_spec

KEY = "wizard"
ORDER = ("material", "dimensions", "choice", "calculation")  # each depends on those before
TYPED = "typed"  # what was typed before an article was known
DRAFT = "dimensions_draft"  # step 2 as typed when the display mode was switched
NEW = "new"  # the choice "keep as a new entry"; else the choice is an entry id
SHEET_FIELDS = ("sheet_length", "profile", "margin_mode", "margin_percent", "margin_left",
                "margin_right")
create_access = require_capability("create_jobs")
get_or_post = require_http_methods(["GET", "POST"])


class MaterialForm(BootstrapMixin, forms.Form):
    quick = True
    material = forms.ModelChoiceField(
        RawMaterial.objects.exclude(status=RawMaterial.Status.ARCHIVED),
        label=_("Matière première"))


def _decimal_box() -> forms.TextInput:
    """A text box, so that a comma or a point reaches the server; no browser history over the
    suggestions."""
    return forms.TextInput(attrs={"inputmode": "decimal", "autocomplete": "off"})


def _length(label: Any) -> forms.DecimalField:
    return TypedLength(label=label, required=False, min_value=0, max_digits=9,
                       decimal_places=3, widget=_decimal_box())


def _points(data: Any) -> Any:
    """The posted data with a point in the decimal values: what the session keeps and reads."""
    data = data.copy()
    for name, field in {**DimensionsForm.base_fields, **TypedForm.base_fields}.items():
        if isinstance(field, forms.DecimalField) and name in data:
            data[name] = data[name].strip().replace(",", ".")
    return data


class DimensionsForm(BootstrapMixin, forms.Form):
    """Validated as the code check will read it; `dimensioning` is set when valid."""
    part = forms.ChoiceField(label=_("Type de pièce"), choices=[
        ("body", _("Corps 3 pièces")), ("drd", "DRD"), ("end", "END"), ("eoe", "EOE")])
    diameter = _length(_("Diamètre"))
    can_height = _length(_("Hauteur boîte"))
    sheet_length = _length(_("Longueur de feuille"))
    profile = forms.ChoiceField(label=_("Profil"), required=False,
                                choices=[("", "—"), *Sheet.Profile.choices])
    margin_mode = forms.ChoiceField(label=_("Marges"), required=False,
                                    choices=Sheet.MarginMode.choices)
    margin_percent = _length(_("Marge (%)"))
    margin_left = _length(_("Marge gauche"))
    margin_right = _length(_("Marge droite"))
    flan_height = _length("Hw")
    flan_length = _length("BBL")
    cans_per_blank = forms.IntegerField(label=_("Boîtes par flan"), required=False, min_value=1,
                                        max_value=2)
    blank_diameter = _length(_("Diamètre du flan"))
    reserve_band = _length(_("Réserve de soudure"))
    overlap = _length(_("Recouvrement"))

    def __init__(self, *args: Any, material: RawMaterial | None, simple: bool = False,
                 **kwargs: Any) -> None:
        """`simple`: the workbook's words, and the flan length is typed per can. Data is in
        the mode's own figures; `initial` is stored ones; `dimensioning` is always Hw."""
        if simple and kwargs.get("initial"):
            kwargs["initial"] = convert(kwargs["initial"], show=True)
        super().__init__(*args, **kwargs)
        self.material, self.simple = material, simple
        if simple:
            for name, label in LABELS.items():
                if name in self.fields:
                    self.fields[name].label = label
            self.fields["flan_height"].help_text = _("Par boîte.")
            self.fields["sheet_length"].help_text = _(
                "Feuille festonnée : longueur moyenne, sans les dents.")
        if material and material.supply_form == RawMaterial.SupplyForm.BUNDLE:  # BR-24
            for name in SHEET_FIELDS:
                del self.fields[name]

    def clean(self) -> dict[str, Any]:
        data = super().clean() or {}
        if self.errors:
            return data
        if "margin_mode" in self.fields:  # a hidden box may still hold a value
            mode = data.get("margin_mode") or Sheet.MarginMode.NONE
            if mode != Sheet.MarginMode.PERCENT:
                data["margin_percent"] = None
            if mode not in (Sheet.MarginMode.BOTH, Sheet.MarginMode.EACH):
                data["margin_left"] = data["margin_right"] = None
            elif mode == Sheet.MarginMode.BOTH:
                data["margin_right"] = data["margin_left"]
        values = {k: v for k, v in data.items() if v not in (None, "")}
        values.setdefault("cans_per_blank", CANS_PER_BLANK)
        values.setdefault("reserve_band", RESERVE_BAND)
        if self.simple and "flan_height" in values:
            values["flan_height"] *= values["cans_per_blank"]
        try:
            self._check(values)
        except ServiceError as error:
            self.add_error(error.field if error.field in self.fields else None, error.message)
        return data

    def _check(self, values: dict[str, Any]) -> None:
        assert self.material is not None
        self.dimensioning = entries.Dimensioning(material=self.material, **values)
        entries.check_code(self.dimensioning)


def _required_length(label: Any) -> forms.DecimalField:
    return TypedLength(label=label, min_value=Decimal("0.001"), max_digits=9,
                       decimal_places=3, widget=_decimal_box())


class TypedForm(DimensionsForm):
    """Dimensions typed without choosing an article (FS §5.7). The sheet width is the usable
    one: no margins. `dimensioning.material` is not saved."""
    quick = True
    nature = forms.ChoiceField(label=_("Type d'acier"), choices=lists.nature_choices)
    thickness = _required_length(_("Épaisseur"))
    sheet_width = _required_length(_("Largeur de feuille"))

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, material=None, **kwargs)
        self.fields["nature"].list_key = lists.NATURE  # type: ignore[attr-defined]
        for name in SHEET_FIELDS:
            if name.startswith("margin"):
                del self.fields[name]
        old = self.fields["sheet_length"]
        self.fields["sheet_length"] = _required_length(old.label)
        self.fields["sheet_length"].help_text = old.help_text
        self.fields["sheet_length"].widget.attrs["class"] = "form-control"
        self.order_fields(("nature", "thickness", "sheet_width", "sheet_length", "profile"))

    def _check(self, values: dict[str, Any]) -> None:
        article = RawMaterial(
            supply_form=RawMaterial.SupplyForm.COIL, nature=values.pop("nature"),
            thickness=values.pop("thickness"), width=values.pop("sheet_width"))
        self.dimensioning = entries.Dimensioning(material=article, **values)
        entries.check_inputs(self.dimensioning)


def _material(state: dict[str, Any]) -> RawMaterial | None:
    return MaterialForm.base_fields["material"].queryset.filter(  # type: ignore[attr-defined]
        pk=state.get("material")).first()


def _save(request: HttpRequest, **changes: Any) -> None:
    """A changed material, dimension or choice cancels everything decided after it."""
    state = dict(request.session.get(KEY, {}))
    for position, key in enumerate(ORDER):
        if key in changes and state.get(key) != changes[key]:
            for later in ORDER[position + 1:]:
                state.pop(later, None)
    request.session[KEY] = {**state, **changes}


def _typed(state: dict[str, Any]) -> tuple[RawMaterial, DimensionsForm] | str:
    """The valid input of steps 1 and 2, else the name of the page to go back to."""
    material = _material(state)
    if material is None or "dimensions" not in state:
        return "cutting:wizard_material"
    form = DimensionsForm(state["dimensions"], material=material)
    if not form.is_valid():  # reference data changed since step 2
        return "cutting:wizard_dimensions"
    return material, form


def _entry(pk: Any) -> PsfEntry | None:
    return PsfEntry.objects.exclude(status=PsfEntry.Status.ARCHIVED).select_related(
        "sheet__raw_material", "product__cut_reference").filter(pk=pk).first()


def switch_mode(request: HttpRequest, fields: Any, key: str) -> None:
    """The switch on a dimension form: what was typed is kept, unchecked, as stored figures."""
    posted = _points(request.POST)
    typed: dict[str, Any] = {name: posted.get(name, "") for name in fields}
    if is_simple(request.user):
        typed = convert(typed, show=False)
    if save_display_mode(request.user, request.POST["display_mode"]):
        request.session[key] = typed


# --- Start from typed dimensions (FS §10.1) --------------------------------------------------
def _new_article_urls(d: entries.Dimensioning) -> dict[str, str]:
    """The article form filled with the typed values, as a coil or as a bundle."""
    typed = {"nature": d.material.nature, "thickness": _text(d.material.thickness),
             "width": _text(d.material.width), "next": "typed"}
    profile = d.profile or (Sheet.Profile.RECT if d.part == "body" else Sheet.Profile.SCROLL)
    bundle = {"sheet_length": _text(d.sheet_length), "profile": profile}
    url = reverse("refdata:material_create")
    return {supply_form: f"{url}?{urlencode({'supply_form': supply_form, **typed, **extra})}"
            for supply_form, extra in ((RawMaterial.SupplyForm.COIL.value, {}),
                                       (RawMaterial.SupplyForm.BUNDLE.value, bundle))}


def _start_check(request: HttpRequest, source: entries.Source,
                 d: entries.Dimensioning) -> HttpResponse:
    """Fill steps 1 and 2 with the article found and go to the code check."""
    material, sheet = source.material, source.sheet
    typed = request.session[TYPED]
    values = {name: typed.get(name, "") for name in DimensionsForm(material=material).fields}
    if sheet and "sheet_length" in values:  # a coil trimmed to the typed width
        for name, value in _margins({name: getattr(sheet, name) for name in (
                "margin_mode", "margin_percent", "margin_left", "margin_right")}).items():
            values[name] = _text(value)
    if source.size != (d.material.width, d.sheet_length):
        messages.info(request, _("Dimensions de la matière utilisées : %(size)s mm.") % {
            "size": " × ".join(_text(v) for v in source.size)})
    _save(request, material=material.pk, dimensions=values)
    return redirect("cutting:wizard_check")


@login_required
@create_access
@get_or_post
def typed_step(request: HttpRequest) -> HttpResponse:
    """Finds the article of the typed sheet, else offers to add it. `material` chooses among
    several; in a GET it is the article just added, applied to what was typed."""
    posted = request.method == "POST"
    if posted and "display_mode" in request.POST:
        switch_mode(request, TypedForm().fields, TYPED)
        return redirect("cutting:wizard_typed")
    simple = is_simple(request.user)
    stored = request.session.get(TYPED)
    wanted = (request.POST if posted else request.GET).get("material", "")
    data: Any = _points(request.POST) if posted else None
    if not posted and wanted and stored:
        data = convert(stored, show=True) if simple else stored
    form = TypedForm(data, initial=stored, simple=simple)
    candidates: list[entries.Source] = []
    add: dict[str, str] = {}
    error = ""
    if data is not None and form.is_valid():
        if posted:
            typed = {name: data.get(name, "") for name in form.fields}
            request.session[TYPED] = convert(typed, show=False) if simple else typed
        found = entries.find_materials(form.dimensioning)
        chosen = [s for s in found if str(s.material.pk) == wanted] if wanted else found
        if len(chosen) == 1:
            return _start_check(request, chosen[0], form.dimensioning)
        if wanted:
            error = str(_("Cette matière ne donne pas la feuille saisie."))
        candidates = found
        if not found:
            add = _new_article_urls(form.dimensioning)
    return render(request, "cutting/wizard_typed.html", {
        "step": 2, "form": form, "candidates": candidates, "add": add, "error": error},
        status=400 if form.errors or error else 200)


# --- Step 3 ----------------------------------------------------------------------------------
def _text(value: Any) -> str:
    """A stored value written as it would be typed."""
    if value is None:
        return ""
    return f"{value.normalize():f}" if isinstance(value, Decimal) else str(value)


def _margins(values: Mapping[str, Any]) -> dict[str, Any]:
    """From the cleaned data of step 2 (none for a bundle)."""
    return {"margin_mode": values.get("margin_mode") or Sheet.MarginMode.NONE,
            "margin_percent": values.get("margin_percent"),
            "margin_left": values.get("margin_left") or Decimal(0),
            "margin_right": values.get("margin_right") or Decimal(0)}


def _order_on(entry: PsfEntry, material: RawMaterial,
              typed: dict[str, Any]) -> tuple[RawMaterial | None, dict[str, Any]]:
    """(article, margins) the entry is ordered with: the chosen article when it gives the
    entry's sheet, else the entry's own one (None when its sheet has no article)."""
    own = entry.sheet
    stored = _margins({name: getattr(own, name) for name in typed})
    tries = [stored, typed] if material.pk == own.raw_material_id else [typed, stored]
    for margins in tries:
        if entries.sheet_fits(entry, material, **margins):
            return material, margins
    return own.raw_material, stored


def _stored_input(entry: PsfEntry, material: RawMaterial, margins: dict[str, Any],
                  typed: dict[str, str],
                  differences: tuple[match.Difference, ...]) -> dict[str, str]:
    """Step 2 with the typed values replaced by the entry's stored ones (FS §5.7)."""
    names = DimensionsForm(material=material).fields
    values = {name: typed.get(name, "") for name in names}
    values["part"] = entry.product.cut_reference.part_kind
    for difference in differences:
        if difference.field in values:
            values[difference.field] = _text(difference.known)

    def replace(name: str, stored: Any, default: Any = None) -> None:
        current = values.get(name)
        if name in values and (Decimal(current) if current else default) != stored:
            values[name] = _text(stored)

    if values["part"] == "body":  # the order takes the entry's soudure values
        replace("reserve_band", entry.product.reserve_band, RESERVE_BAND)
        replace("overlap", entry.product.overlap_info, WELD_OVERLAP)
    if "sheet_length" in values:  # a coil: the sheet fields
        sheet = entry.sheet
        scroll = sheet.profile == Sheet.Profile.SCROLL
        replace("sheet_length", sheet.mean_width if scroll else sheet.length)
        default = Sheet.Profile.RECT if values["part"] == "body" else Sheet.Profile.SCROLL
        if (values["profile"] or default) != sheet.profile:
            values["profile"] = sheet.profile
        values["margin_mode"] = margins["margin_mode"]
        replace("margin_percent", margins["margin_percent"])
        replace("margin_left", margins["margin_left"], Decimal(0))
        replace("margin_right", margins["margin_right"], Decimal(0))
    return values


@login_required
@create_access
@get_or_post
def material_step(request: HttpRequest) -> HttpResponse:
    """`?material=` preselects an article, such as one just added."""
    state = request.session.get(KEY, {})
    form = MaterialForm(request.POST or None, initial={
        "material": request.GET.get("material") or state.get("material")})
    filter_form = MaterialFilterForm(request.GET or None)
    if request.method == "GET":
        field = cast("forms.ModelChoiceField[RawMaterial]", form.fields["material"])
        field.queryset = filter_form.apply(cast("QuerySet[RawMaterial]", field.queryset))
    if request.method == "POST" and form.is_valid():
        _save(request, material=form.cleaned_data["material"].pk)
        return redirect("cutting:wizard_dimensions")
    return render(request, "cutting/wizard_material.html", {
        "step": 1, "form": form, "filter_form": filter_form},
        status=400 if form.errors else 200)


@login_required
@create_access
@get_or_post
def dimensions_step(request: HttpRequest) -> HttpResponse:
    state = request.session.get(KEY, {})
    material = _material(state)
    if material is None:
        return redirect("cutting:wizard_material")
    if request.method == "POST" and "display_mode" in request.POST:
        switch_mode(request, DimensionsForm(material=material).fields, DRAFT)
        return redirect("cutting:wizard_dimensions")
    simple = is_simple(request.user)
    draft = request.session.pop(DRAFT, None) if request.method == "GET" else None
    data = _points(request.POST) if request.method == "POST" else None
    form = DimensionsForm(data, material=material, simple=simple,
                          initial=draft or state.get("dimensions"))
    if data is not None and form.is_valid():
        typed = {k: data.get(k, "") for k in form.fields}
        _save(request, dimensions=convert(typed, show=False) if simple else typed)
        return redirect("cutting:wizard_check")
    bundle = material.supply_form == RawMaterial.SupplyForm.BUNDLE
    return render(request, "cutting/wizard_dimensions.html", {
        "step": 2, "form": form, "material": material,
        "sheet": material.sheets.first() if bundle else None},
        status=400 if form.errors else 200)


@login_required
@create_access
@get_or_post
def check_step(request: HttpRequest) -> HttpResponse:
    """A match or warning offers the entry (`use`); any result but a match can be kept as a
    new one (`keep`). Correcting is going back to step 2."""
    state = request.session.get(KEY, {})
    found = _typed(state)
    if isinstance(found, str):
        return redirect(found)
    material, form = found
    result = entries.check_code(form.dimensioning)
    entry = _entry(result.entry) if result.entry else None
    can_keep = result.kind != match.MATCH
    order_material, margins = (
        _order_on(entry, material, _margins(form.cleaned_data)) if entry else (None, {}))
    error, status = "", 200
    if request.method == "POST":
        action = request.POST.get("action")
        if action == "keep" and can_keep:
            _save(request, choice=NEW)
            return redirect("cutting:wizard_quantity")
        # `entry` is the one the user saw: another may have been saved since.
        if action != "use" or not entry or request.POST.get("entry") != str(entry.pk):
            error, status = str(_("La vérification a changé : choisissez de nouveau.")), 409
        elif order_material and order_material.status == RawMaterial.Status.ARCHIVED:
            error, status = str(_("La matière de cette entrée est archivée.")), 400
        else:
            target = order_material or material
            _save(request, material=target.pk, choice=entry.pk, dimensions=_stored_input(
                entry, target, margins, state["dimensions"], result.differences))
            return redirect("cutting:wizard_quantity")
    return render(request, "cutting/wizard_check.html", {
        "step": 3, "result": result, "material": material, "entry": entry,
        "order_material": order_material, "can_keep": can_keep, "error": error,
        "notices": codecheck.notices(form.dimensioning, entry) if entry else [],
        "report": codecheck.report(form.dimensioning, result, entry, is_simple(request.user))}, status=status)


# --- Steps 4 and 5 ---------------------------------------------------------------------------
def _order_input(state: dict[str, Any]) -> dict[str, Any] | str:
    """Arguments of `entries.preview_order` from steps 1 to 3 (without the quantity), else
    the name of the page to go back to."""
    found = _typed(state)
    if isinstance(found, str):
        return found
    material, typed = found
    choice = state.get("choice")
    entry = None if choice in (None, NEW) else _entry(choice)
    if choice is None or (choice != NEW and entry is None):
        return "cutting:wizard_check"
    inputs: dict[str, Any] = {"entry": entry, "dimensioning": typed.dimensioning}
    if entry:
        inputs["material"], margins = _order_on(entry, material, _margins(typed.cleaned_data))
        inputs.update(margins if inputs["material"] else {})
    return inputs


def _back_to_check(request: HttpRequest) -> HttpResponse:
    state = request.session[KEY]
    del state["choice"], state["calculation"]
    request.session[KEY] = state
    return redirect("cutting:wizard_check")


def _bundles(material: RawMaterial | None, sheets: int | None) -> int | None:
    """Sheets required as whole bundles, when the article says how many a bundle holds."""
    if not (material and material.sheets_per_bundle and sheets):
        return None
    return ceil(Decimal(sheets) / material.sheets_per_bundle)


def _proposal(entry: PsfEntry) -> dict[str, Any]:
    """The code of a new entry segment by segment (FS §5.8)."""
    code, segments = entry.article_code, []
    if code:  # empty when no dimension code is left
        dimension = entry.sheet.dimension_code
        rows = [
            (_("Famille"), code[0], _("Découpe"), False),
            (_("Dimension"), code[1:3], dimension.label if dimension else "",
             entry.proposed_dimension),
            (_("Nature"), code[3], lists.psf_natures().get(code[3], ""), False),
            (_("Type"), code[4], psf.REF_TYPES.get(code[4], ""), False),
            (_("Coupe"), code[5:7], entry.product.cut_reference.label_fr, entry.proposed_cut),
            (_("Phase"), code[7], _("Découpe"), False),
            (_("Exécution"), code[8], psf.EXECUTIONS.get(code[8], ""), False)]
        segments = [{"name": name, "value": value, "meaning": meaning, "proposed": proposed}
                    for name, value, meaning, proposed in rows]
    return {"code": code, "designation": entry.designation, "segments": segments}


def _results(entry: PsfEntry, snapshot: dict[str, Any], new: bool,
             simple: bool) -> dict[str, Any]:
    """Drawing and results, under the names the job page uses."""
    plan = snapshot["plan"]
    if simple:
        return {"plan": plan, "simple": simple_view(snapshot, entry.designation),
                "code_label": code_label(snapshot), "designation": entry.designation,
                "proposal": _proposal(entry) if new else None}
    strategy = plan["geometry"]["strategy"]
    return {"plan": plan, "snapshot": snapshot,
            "svg": mark_safe(render_svg(plan, entry.designation)),  # render_svg escapes
            "legend": dimension_legend(plan), "explain": explain(snapshot),
            "execution": psf.EXECUTIONS[psf.EXECUTION_BY_STRATEGY[strategy]],
            "proposal": _proposal(entry) if new else None}


@login_required
@create_access
@get_or_post
def quantity_step(request: HttpRequest) -> HttpResponse:
    """Drawing and results appear only once the calculation is confirmed (BR-21)."""
    state = request.session.get(KEY, {})
    ready = _order_input(state)
    if isinstance(ready, str):
        return redirect(ready)
    entry = ready["entry"]

    calculation = state.get("calculation")
    if request.method == "POST":
        form = QuantityForm(request.POST)
        if form.is_valid():
            _save(request, calculation={
                name: request.POST.get(name, "") for name in form.fields})
            return redirect("cutting:wizard_quantity")
        calculation = None
    else:
        form = QuantityForm(calculation)

    context: dict[str, Any] = {"step": 4, "form": form, "entry": entry}
    status = 200
    if calculation and form.is_valid():
        try:
            calculated, snapshot = entries.preview_order(
                cast(User, request.user), **form.cleaned_data, **ready)
        except ServiceError as error:
            if error.code == "E-MATCH":  # saved by someone else meanwhile (FS §10.2)
                return _back_to_check(request)
            form.add_service_error(error)
            status = error.status
        else:
            context.update(_results(calculated, snapshot, new=entry is None,
                                    simple=is_simple(request.user)))
    elif form.errors:
        status = 400
    return render(request, "cutting/wizard_quantity.html", context, status=status)


def _typed_values(state: dict[str, Any], material: RawMaterial,
                  simple: bool) -> list[dict[str, str]]:
    """Every value typed or chosen, under its step 2 label (FS §10.2)."""
    form = DimensionsForm(material=material, simple=simple)
    typed = convert(state["dimensions"], show=True) if simple else state["dimensions"]
    rows = [{"label": str(_("Matière première")), "value": str(material)}]
    for name, field in form.fields.items():
        value = typed.get(name, "")
        if value and isinstance(field, forms.ChoiceField):
            value = str(dict(field.choices).get(value, value))  # type: ignore[arg-type]
        if value:
            rows.append({"label": str(field.label), "value": value})
    return rows


def _summary(ready: dict[str, Any], entry: PsfEntry, snapshot: dict[str, Any],
             simple: bool) -> dict[str, Any]:
    """FS §10.2: what is confirmed."""
    if ready["entry"]:
        material = ready["material"] or entry.sheet.raw_material
    else:
        material = ready["dimensioning"].material
    result = snapshot["plan"]["result"]
    return {"new": ready["entry"] is None, "material": material,
            "code": entry.article_code, "designation": entry.designation,
            "quantity": snapshot["inputs"]["quantity"], "unit": snapshot["inputs"]["unit"],
            "pieces_per_sheet": result["pieces_per_sheet"] * (
                entry.product.cans_per_blank if simple else 1), "sheets": result["sheets"],
            "bundles": _bundles(material, result["sheets"])}


@login_required
@create_access
@get_or_post
def confirm_step(request: HttpRequest) -> HttpResponse:
    """Saves the calculated order, and the entry when it is new (BR-19). The code check is
    repeated: an entry matching meanwhile is proposed instead."""
    user = cast(User, request.user)
    state = request.session.get(KEY, {})
    ready = _order_input(state)
    if isinstance(ready, str):
        return redirect(ready)
    form = QuantityForm(state.get("calculation"))
    if not form.is_valid():
        return redirect("cutting:wizard_quantity")

    error, status = "", 200
    simple = is_simple(user)
    new: dict[str, Any] = {}
    check_form = None
    if ready["entry"] is None:
        new = codecheck.confirmation(ready["dimensioning"], simple)
        if new.pop("matched"):
            return _back_to_check(request)
        check_form = NewEntryForm(request.POST or None, values=new.pop("retype"),
                                  labels=LABELS if simple else None)
        new["typed"] = _typed_values(state, ready["dimensioning"].material, simple)
    if request.method == "POST":
        if check_form is not None and not check_form.is_valid():
            status = 400
        else:
            try:
                job = entries.confirm_order(user, shown=request.POST.get("shown", ""),
                                            **form.cleaned_data, **ready)
            except ServiceError as refused:
                if refused.code == "E-MATCH":
                    return _back_to_check(request)
                error, status = str(refused.message), refused.status
            else:
                del request.session[KEY]
                messages.success(request, _("Ordre enregistré."))
                return redirect("cutting:job_detail", job.pk)
    try:
        entry, snapshot = entries.preview_order(user, **form.cleaned_data, **ready)
    except ServiceError as refused:
        if refused.code == "E-MATCH":
            return _back_to_check(request)
        return redirect("cutting:wizard_quantity")  # which shows the reason
    return render(request, "cutting/wizard_confirm.html", {
        "step": 5, "summary": _summary(ready, entry, snapshot, simple), "plan": snapshot["plan"],
        "proposal": _proposal(entry) if ready["entry"] is None else None,
        "shown": entries.shown_key(entry, snapshot), "error": error,
        "check_form": check_form, **new}, status=status)


# --- Start from a saved entry (FS §5.6) ------------------------------------------------------
@login_required
@create_access
@require_POST
def start_from_entry(request: HttpRequest, pk: int) -> HttpResponse:
    """Fills every field and goes to the quantity step. `material` (optional) orders the
    entry on another article giving the same sheet."""
    entry = get_object_or_404(PsfEntry.objects.exclude(status=PsfEntry.Status.ARCHIVED)
                              .select_related("sheet__raw_material", "product__cut_reference"),
                              pk=pk)
    wanted = request.POST.get("material", "")
    chosen = _material({"material": int(wanted)} if wanted.isdecimal() else
                       {"material": None if wanted else entry.sheet.raw_material_id})
    target, margins = _order_on(entry, chosen, _margins({})) if chosen else (None, {})
    if target is None or target.status == RawMaterial.Status.ARCHIVED or (
            wanted and target != chosen):
        messages.error(request, _("Cette matière ne permet pas de commander cette entrée."))
        return redirect("cutting:wizard_material")
    found = entry.dimension_set()
    typed = {name: _text(getattr(found, name)) for name in (
        "diameter", "can_height", "flan_height", "flan_length", "cans_per_blank",
        "blank_diameter")}
    request.session[KEY] = {
        "material": target.pk, "choice": entry.pk,
        "dimensions": _stored_input(entry, target, margins, typed, ())}
    return redirect("cutting:wizard_quantity")


# --- Pieces per sheet on a bundle (FS §6.5) --------------------------------------------------
def _bundle_count(material: RawMaterial, sheet: Sheet, data: dict[str, Any]) -> dict[str, Any]:
    """Declared: an indication of the sheets required, with no drawing, entry or order.
    Estimate: the layout count of the entry's part on this sheet, against the declared one."""
    quantity, entry = data["quantity"], data["entry"]
    if data["mode"] == BundleForm.DECLARED:
        count = data["declared_count"]
        needed = quantities(sheet_spec(sheet), count, quantity, data["reject_allowance"] or 0)
        return {"status": count_check(count, None), "entry": None, "pieces": count,
                "declared": count, "can_order": False,
                "bundles": _bundles(material, needed["sheets"]), **needed}
    reject = data["reject_allowance"]
    if reject is None:
        reject = entry.product.default_reject_allowance or Decimal(0)
    plan = estimate_on(entry, sheet, quantity, reject, data["unit"])
    count = plan.layout.count * entry.product.cans_per_blank
    declared = (material.declared_count
                if material.declared_product_id == entry.product_id else None)
    needed = plan.quantities or {}
    return {"status": count_check(declared, count), "entry": entry, "pieces": count,
            "declared": declared, "can_order": entries.sheet_fits(entry, material),
            "bundles": _bundles(material, needed.get("sheets")), **needed}


@login_required
@create_access
@require_GET
def bundle_count(request: HttpRequest, pk: int) -> HttpResponse:
    """A read-only calculation, so the form is sent with GET."""
    material = get_object_or_404(
        RawMaterial.objects.exclude(status=RawMaterial.Status.ARCHIVED),
        pk=pk, supply_form=RawMaterial.SupplyForm.BUNDLE)
    sheet = material.sheets.exclude(status=Sheet.Status.ARCHIVED).order_by("pk").first()
    if sheet is None:
        raise Http404
    form = BundleForm(request.GET or None,
                      initial={"declared_count": material.declared_count})
    if is_simple(request.user):
        form.fields["declared_count"].label = _("Nbre flan ou coupe / feuille déclaré")
    count, status = None, 200
    if form.is_bound:
        if form.is_valid():
            try:
                count = _bundle_count(material, sheet, form.cleaned_data)
            except ServiceError as error:
                form.add_service_error(error)
                status = error.status
        else:
            status = 400
    return render(request, "cutting/wizard_bundle.html", {
        "form": form, "material": material, "sheet": sheet, "count": count,
        "candidates": getattr(form, "candidates", [])}, status=status)
