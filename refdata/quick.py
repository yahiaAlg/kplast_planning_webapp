"""Quick-add entries for the reference records and value lists."""
from __future__ import annotations

from typing import Any

from django.urls import reverse
from django.utils.translation import gettext_lazy as _

from core.errors import ServiceError
from core.permissions import is_admin
from core.quick import Quick, register
from refdata import lists, services
from refdata.forms import (CanFormatForm, CatalogueVersionForm, CutReferenceForm,
                           CuttingProductForm, DimensionCodeForm, ListValueForm, RawMaterialForm,
                           SheetForm, SourceDocumentForm)
from refdata.models import CatalogueVersion


def _plain(form_class: type) -> Any:
    return lambda data, files, user: form_class(data, files, auto_id="quick_%s")


def _list_value(name: str) -> Quick:
    return Quick(
        lists.TITLES[name], lambda: reverse("refdata:list_values", args=[name]),
        create=lambda: reverse("refdata:list_value_create", args=[name]),
        form=lambda data, files, user: ListValueForm(data, name=name, auto_id="quick_%s"),
        value=(lambda v: v.code) if name == lists.NATURE else (lambda v: f"v{v.pk}"),
        attrs=(lambda v: {}) if name == lists.NATURE else (lambda v: {"data-base": v.base}))


def _target_version() -> CatalogueVersion | None:
    """The version whose codes the forms offer: the latest published one, else the latest."""
    published = CatalogueVersion.objects.filter(published_at__isnull=False).order_by("-number")
    return published.first() or CatalogueVersion.objects.order_by("-number").first()


def _may_add_code(user: Any) -> bool:
    version = _target_version()
    return version is not None and (version.published_at is None or is_admin(user))


def _code(form_class: type) -> Any:
    def build(data: Any, files: Any, user: Any) -> Any:
        version = _target_version()
        assert version is not None
        form = form_class(data, files, auto_id="quick_%s", initial={"version": version.pk})
        field = form.fields["version"]
        field.queryset = CatalogueVersion.objects.filter(pk=version.pk)
        if version.published_at:
            field.help_text = _("Catalogue publié : cet ajout change des codes PSF en service.")
        return form
    return build


def _versions_page() -> str:
    version = _target_version()
    return (reverse("refdata:version_detail", args=[version.pk]) if version
            else reverse("refdata:version_list"))


def _material(data: Any, files: Any, user: Any) -> Any:
    return RawMaterialForm(data, auto_id="quick_%s")


def _save_material(form: Any, user: Any) -> Any:
    data = dict(form.cleaned_data)
    confirmed = data.pop("confirm_duplicate")
    try:
        return services.register_material(user, confirm_duplicate=confirmed, **data)
    except ServiceError as error:
        form.add_service_error(error)
        return None


class _NewFormatForm(CanFormatForm):
    """Parts are added on the format page, so it starts as a draft."""
    class Meta(CanFormatForm.Meta):
        fields = ["name", "type", "line_speed"]


def _record(title: Any, name: str, form_class: type, **kwargs: Any) -> Quick:
    return Quick(title, lambda: reverse(f"refdata:{name}_list"),
                 create=lambda: reverse(f"refdata:{name}_create"), form=_plain(form_class),
                 **kwargs)


def register_all() -> None:
    for name in lists.TITLES:
        register(f"list:{name}", _list_value(name))
    register("refdata.sheet", _record(_("Feuille"), "sheet", SheetForm))
    register("refdata.cuttingproduct", _record(_("Produit"), "product", CuttingProductForm))
    register("refdata.sourcedocument", _record(_("Plan source"), "drawing", SourceDocumentForm))
    register("refdata.canformat", _record(_("Format"), "format", _NewFormatForm))
    register("refdata.rawmaterial", Quick(
        _("Matière première"), lambda: reverse("refdata:material_list"),
        capability="register_material", create=lambda: reverse("refdata:material_create"),
        form=_material, save=_save_material))
    for key, title, form_class in (
            ("refdata.dimensioncode", _("Code dimension"), DimensionCodeForm),
            ("refdata.cutreference", _("Référence de coupe"), CutReferenceForm)):
        register(key, Quick(title, _versions_page, create=_versions_page,
                            form=_code(form_class), allowed=_may_add_code))
    register("refdata.catalogueversion", Quick(
        _("Version de catalogue"), lambda: reverse("refdata:version_list"),
        create=lambda: reverse("refdata:version_list"), form=_plain(CatalogueVersionForm)))
    register("refdata.psfentry", Quick(_("Entrées enregistrées"),
                                       lambda: reverse("cutting:entry_list")))
