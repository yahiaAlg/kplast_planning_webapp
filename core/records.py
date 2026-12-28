"""Administrator deletion and approval of any record.

A deletion takes what cannot exist without the record (shown before confirming), detaches
what can, and may remove released plan revisions. The audit journal is never touched."""
from __future__ import annotations

from contextlib import contextmanager
from dataclasses import dataclass, field
from typing import Any, Iterator

from django.core.exceptions import ValidationError
from django.db import models, transaction
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from core.context import purge_flag
from core.models import PurgeLock, ReferenceModel

# label: (French name, list page)
RECORDS = {
    "refdata.catalogueversion": (_("Version de catalogue"), "refdata:version_list"),
    "refdata.dimensioncode": (_("Code dimension"), "refdata:version_list"),
    "refdata.cutreference": (_("Référence de coupe"), "refdata:version_list"),
    "refdata.sourcedocument": (_("Plan source"), "refdata:drawing_list"),
    "refdata.sheet": (_("Feuille"), "refdata:sheet_list"),
    "refdata.cuttingproduct": (_("Produit"), "refdata:product_list"),
    "refdata.layouttemplate": (_("Gabarit"), "refdata:template_list"),
    "refdata.compatibility": (_("Compatibilité"), "refdata:compatibility"),
    "refdata.canformat": (_("Format"), "refdata:format_list"),
    "refdata.formatpart": (_("Pièce de format"), "refdata:format_list"),
    "refdata.registeritem": (_("Point à valider"), "refdata:register_list"),
    "refdata.rawmaterial": (_("Matière première"), "refdata:material_list"),
    "refdata.psfentry": (_("Entrée PSF"), "cutting:entry_list"),
    "refdata.formercode": (_("Ancien code"), "cutting:entry_list"),
    "refdata.layoutvariant": (_("Variante de disposition"), "cutting:entry_list"),
    "cutting.orderentry": (_("Entrée d'un ordre"), "cutting:job_list"),
    "cutting.countunblock": (_("Déblocage"), "cutting:job_list"),
    "cutting.dismissednotice": (_("Notice masquée"), "cutting:job_list"),
    "cutting.cuttingjob": (_("Travail"), "cutting:job_list"),
    "cutting.planrevision": (_("Révision de plan"), "cutting:job_list"),
    "cutting.approval": (_("Décision"), "cutting:job_list"),
    "cutting.executionrecord": (_("Exécution"), "cutting:job_list"),
    "estimation.consumptionrate": (_("Taux"), "estimation:rate_list"),
    "estimation.unitprice": (_("Prix"), "estimation:price_list"),
    "estimation.machine": (_("Machine"), "estimation:machine_list"),
    "estimation.machineprofile": (_("Profil de vitesse"), "estimation:machine_list"),
    "estimation.estimate": (_("Estimation"), "estimation:estimate_list"),
    "estimation.estimateline": (_("Ligne d'estimation"), "estimation:estimate_list"),
}
# Optional links that are emptied instead of deleting the record that holds them.
DETACH = {
    ("refdata.layouttemplate", "drawing"), ("refdata.sheet", "source_document"),
    ("refdata.cuttingproduct", "source_document"), ("refdata.sheet", "dimension_code"),
    ("cutting.planrevision", "template"), ("estimation.estimateline", "rate"),
    ("refdata.sheet", "raw_material"), ("refdata.rawmaterial", "declared_product"),
    ("refdata.psfentry", "template"),
    ("estimation.estimateline", "unit_price"),
}
OWNERS = {"estimation.estimateline": "estimate"}  # a result with a missing line is wrong


def label(obj: models.Model) -> str:
    return obj._meta.label_lower


@dataclass
class Deletion:
    delete: dict[tuple[str, Any], Any] = field(default_factory=dict)  # children first
    detach: dict[tuple[str, Any], tuple[Any, set[str]]] = field(default_factory=dict)

    @property
    def released(self) -> list[Any]:
        return [o for (name, _pk), o in self.delete.items()
                if name == "cutting.planrevision" and o.released_at]

    def groups(self) -> list[tuple[Any, list[str]]]:
        found: dict[str, list[str]] = {}
        for (name, _pk), obj in self.delete.items():
            found.setdefault(name, []).append(str(obj))
        return [(RECORDS[name][0], names) for name, names in found.items()]

    def detached(self) -> list[str]:
        return [f"{RECORDS[key[0]][0]} : {obj}" for key, (obj, _f) in self.detach.items()
                if key not in self.delete]


def collect(root: models.Model) -> Deletion:
    plan = Deletion()
    seen: set[tuple[str, Any]] = set()

    def visit(obj: Any) -> None:
        key = (label(obj), obj.pk)
        if key in seen:
            return
        seen.add(key)
        for link in obj._meta.get_fields(include_hidden=True):
            if not (link.auto_created and (link.one_to_many or link.one_to_one)):
                continue
            if link.related_model._meta.auto_created or link.on_delete not in (
                    models.CASCADE, models.PROTECT):
                continue
            name = link.field.name
            for child in link.related_model._base_manager.filter(**{name: obj}):
                if (label(child), name) in DETACH:
                    child_key = (label(child), child.pk)
                    plan.detach.setdefault(child_key, (child, set()))[1].add(name)
                    continue
                if label(child) in OWNERS:
                    visit(getattr(child, OWNERS[label(child)]))
                visit(child)
        plan.delete[key] = obj

    visit(root)
    # A job cannot exist without a revision.
    for (name, _pk), revision in list(plan.delete.items()):
        if name == "cutting.planrevision" and all(
                (name, pk) in plan.delete
                for pk in revision.job.revisions.values_list("pk", flat=True)):
            visit(revision.job)
    return plan


@contextmanager
def purging() -> Iterator[None]:
    """Lifts the lock on released revisions, in this transaction only."""
    with transaction.atomic():
        lock = PurgeLock.objects.create()
        token = purge_flag.set(True)
        try:
            yield
            lock.delete()
        finally:
            purge_flag.reset(token)


def _job_status(revision: Any) -> str:
    if revision.executions.exists():
        return "executed"
    for stamp, status in (("released_at", "released"), ("approved_at", "approved"),
                          ("submitted_at", "submitted"), ("snapshot", "calculated")):
        if getattr(revision, stamp):
            return status
    return "draft"


@transaction.atomic
def delete(root: models.Model) -> Deletion:
    plan = collect(root)
    jobs: dict[Any, tuple[Any, int]] = {}  # job: its latest revision number before
    formats = {}
    for (name, _pk), obj in plan.delete.items():
        if name == "cutting.planrevision":
            jobs[obj.job_id] = (obj.job, obj.job.current_revision.rev)
        elif name == "cutting.executionrecord":
            job = obj.revision.job
            jobs.setdefault(job.pk, (job, job.current_revision.rev))
        elif name == "refdata.formatpart":
            formats[obj.can_format_id] = obj.can_format
    with purging():
        # Also on records deleted below: they may come after the one they point to.
        for key, (obj, names) in plan.detach.items():
            for name in names:
                setattr(obj, name, None)
            if key[0] == "refdata.layouttemplate":
                obj.validation = "computed"  # no drawing, no drawing proof
            if "raw_material" in names:  # only a coil's sheet has side margins
                obj.margin_mode, obj.margin_percent = "none", None
                obj.margin_left = obj.margin_right = 0
            if "declared_product" in names:
                obj.declared_count = None
            if key[0] == "cutting.planrevision":
                obj.save(update_fields=list(names))
            else:
                obj.save()
        for obj in plan.delete.values():
            obj.delete()
        for pk, (job, latest) in jobs.items():
            if ("cutting.cuttingjob", pk) in plan.delete or job.status == "cancelled":
                continue
            current = job.current_revision
            executed_gone = job.status == "executed" and not current.executions.exists()
            if current.rev != latest or executed_gone:
                job.status = _job_status(current)
                job.lock_version += 1
                job.save()
    for pk, can_format in formats.items():  # an incomplete format cannot stay active
        if ("refdata.canformat", pk) not in plan.delete and can_format.status == "active":
            can_format.status = "draft"
            can_format.save()
    return plan


def approval_label(obj: Any) -> Any:
    """What "approve" means for this record now; None if there is nothing to approve."""
    if label(obj) == "refdata.psfentry":
        return None  # validated only with a new catalogue version (BR-20, step 4c)
    if isinstance(obj, ReferenceModel):
        return _("Approuver") if obj.status != ReferenceModel.Status.ACTIVE else None
    if label(obj) == "refdata.registeritem":
        return _("Résoudre") if obj.status != "resolved" else None
    if label(obj) == "refdata.catalogueversion":
        return None if obj.published_at or obj.number == 0 else _("Publier")
    return None


@transaction.atomic
def approve(obj: Any) -> None:
    if approval_label(obj) is None:
        raise ValidationError(_("Rien à approuver."))
    if isinstance(obj, ReferenceModel):
        obj.status = ReferenceModel.Status.ACTIVE
        if label(obj) == "refdata.canformat":
            can_format: Any = obj
            needed = {"body", "top"} | ({"bottom"} if can_format.type == "3P" else set())
            if not needed <= set(can_format.parts.values_list("role", flat=True)):
                raise ValidationError(_("Un format actif doit avoir toutes ses pièces."))
        obj.full_clean()
    elif label(obj) == "refdata.registeritem":
        obj.status = "resolved"
    else:
        obj.published_at = timezone.now()
    obj.save()
    if label(obj) == "refdata.rawmaterial":
        _activate_bundle_sheets(obj)


def _activate_bundle_sheets(material: Any) -> None:
    """As "Valider" does: a bundle's draft sheet becomes active with its article."""
    if material.supply_form != "bundle":
        return
    for sheet in material.sheets.filter(status=ReferenceModel.Status.DRAFT):
        sheet.status = ReferenceModel.Status.ACTIVE
        sheet.full_clean()
        sheet.save()
