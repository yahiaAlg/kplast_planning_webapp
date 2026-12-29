from __future__ import annotations

from typing import Any
from django.db.models import Model
from django.core.exceptions import ValidationError
from django.db.models.signals import m2m_changed, post_save, pre_delete, pre_save
from django.utils.translation import gettext_lazy as _

from core.audit import log_action
from core.permissions import admin_acting
from core.signals import register_audit, register_versioning
from refdata.models import (ListValue, CanFormat, CatalogueVersion, Compatibility, CutReference, CuttingProduct,
                            DimensionCode, FormatPart, FormerCode, LayoutTemplate, LayoutVariant,
                            PsfEntry, RawMaterial, RegisterItem, Sheet, SourceDocument)

PUBLISHED = _("Version publiée : lecture seule.")


def guard_version(sender: type[Any], instance: Any, raw: bool = False, **kwargs: Any) -> None:
    if not (raw or admin_acting()) and instance.pk and sender.objects.filter(
            pk=instance.pk, published_at__isnull=False).exists():
        raise ValidationError(PUBLISHED)


def guard_entry(sender: type[Any], instance: Any, raw: bool = False, **kwargs: Any) -> None:
    """Also covers bulk deletes and moving an entry out of a published version."""
    if not (raw or admin_acting()) and instance.pk and sender.objects.filter(
            pk=instance.pk, version__published_at__isnull=False).exists():
        raise ValidationError(PUBLISHED)


def record_links(sender: type[Any], instance: Any, action: str, model: type[Model], pk_set: set[Any] | None, **kwargs: Any) -> None:
    if action not in ("post_add", "post_remove", "pre_clear"):
        return
    if action == "pre_clear":
        pk_set = set(sender.objects.filter(**{instance._meta.model_name: instance})
                     .values_list(f"{model._meta.model_name}_id", flat=True))
    if not pk_set:
        return
    data = {"model": model._meta.label, "ids": sorted(pk_set)}
    added = action == "post_add"
    log_action(f"link_{action.split('_')[1]}", instance,
               before=None if added else data, after=data if added else None)


def refresh_fingerprints(sender: type[Any], instance: Any, raw: bool = False,
                         **kwargs: Any) -> None:
    """An entry's identity follows its sheet and product (a derived value, not audited)."""
    if raw:
        return
    for entry in instance.psf_entries.all():
        value = entry.dimension_set().fingerprint()
        if value != entry.fingerprint:
            PsfEntry.objects.filter(pk=entry.pk).update(fingerprint=value)


for record in (Sheet, CuttingProduct):
    post_save.connect(refresh_fingerprints, sender=record,
                      dispatch_uid=f"fingerprints_{record.__name__}")

for signal in (pre_save, pre_delete):
    signal.connect(guard_version, sender=CatalogueVersion, dispatch_uid="guard_version")
    for entry in (DimensionCode, CutReference):
        signal.connect(guard_entry, sender=entry, dispatch_uid=f"guard_{entry.__name__}")

for through in (RegisterItem.sheets.through, RegisterItem.products.through):
    m2m_changed.connect(record_links, sender=through, dispatch_uid=f"links_{through.__name__}")

register_audit(CatalogueVersion, DimensionCode, CutReference, SourceDocument, Sheet,
               CuttingProduct, LayoutTemplate, CanFormat, FormatPart, RegisterItem, Compatibility,
               RawMaterial, PsfEntry, FormerCode, LayoutVariant, ListValue)
for reference in (SourceDocument, Sheet, CuttingProduct, CanFormat, RawMaterial, PsfEntry):
    register_versioning(reference)
register_versioning(LayoutTemplate, "product_id", "sheet_id", "strategy")
