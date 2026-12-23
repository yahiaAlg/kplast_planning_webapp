"""Job workflow (requirements §11). Every transition is atomic, role-checked and takes the
caller's lock_version, so a stale write is refused with 409."""
from __future__ import annotations

from typing import Any, Callable, Concatenate, Mapping, ParamSpec, TypeVar
from datetime import date
from decimal import Decimal
from django.contrib.auth.models import User
_P = ParamSpec("_P")
_R = TypeVar("_R")
from functools import wraps

from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from core.context import acting_as
from core.errors import ServiceError
from core.permissions import R, is_admin, require, role_of
from cutting.models import Approval, CuttingJob, ExecutionRecord, PlanRevision
from cutting.planning import build_plan, build_snapshot, digest
from engine import ENGINE_VERSION

S = CuttingJob.Status
INPUTS = ("product", "sheet", "strategy", "quantity", "reject_allowance")


def _action(func: Callable[Concatenate[User, _P], _R]) -> Callable[Concatenate[User, _P], _R]:
    @wraps(func)
    def wrapper(user: User, *args: _P.args, **kwargs: _P.kwargs) -> _R:
        with acting_as(user), transaction.atomic():
            return func(user, *args, **kwargs)

    return wrapper


def _lock(job: CuttingJob, lock_version: int, *allowed: str) -> CuttingJob:
    locked = CuttingJob.objects.select_for_update().get(pk=job.pk)
    if locked.lock_version != int(lock_version):
        raise ServiceError("E-VERSION", _("Le travail a été modifié entre-temps."))
    if locked.status not in allowed:
        raise ServiceError("E-STATE", _("Action impossible dans l'état actuel."))
    return locked


def _move(job: CuttingJob, status: str) -> CuttingJob:
    job.status = status
    job.lock_version += 1
    job.save()
    return job


def _reason(reason: str) -> str:
    if not (reason or "").strip():
        raise ServiceError("E-INPUT", _("Le motif est obligatoire."), "reason", 400)
    return reason.strip()


def _decide(user: User, revision: PlanRevision, kind: str, decision: str, reason: str) -> None:
    Approval.objects.create(revision=revision, kind=kind, decision=decision, user=user,
                            reason=reason, snapshot_sha256=revision.snapshot_sha256)


def _check_snapshot(revision: PlanRevision) -> None:
    if not revision.snapshot or digest(revision.snapshot) != revision.snapshot_sha256:
        raise ServiceError("E-SNAPSHOT", _("Cliché absent ou altéré."))


def _check_quantity(values: Mapping[str, Any]) -> None:
    if int(values["quantity"]) <= 0 or values["reject_allowance"] < 0:
        raise ServiceError("E-INPUT", _("Quantité ou taux de rebut invalide."), "quantity", 400)


@_action
def create_job(user: User, *, unit: str, reject_allowance: Decimal | int = 0, **inputs: Any) -> CuttingJob:
    require(user, "create_jobs")
    inputs["reject_allowance"] = reject_allowance
    _check_quantity(inputs)
    job = CuttingJob.objects.create(requester=user, unit=unit)
    PlanRevision.objects.create(job=job, rev=1, **inputs)
    return job


@_action
def update_inputs(user: User, job: CuttingJob, lock_version: int, **changes: Any) -> CuttingJob:
    """Draft or Calculated (the Admin also Submitted or Cancelled): results are discarded."""
    require(user, "create_jobs")
    extra = (S.SUBMITTED, S.CANCELLED) if is_admin(user) else ()
    job = _lock(job, lock_version, S.DRAFT, S.CALCULATED, *extra)
    job.cancel_reason = ""
    revision = job.current_revision
    for name in INPUTS:
        if name in changes:
            setattr(revision, name, changes[name])
    _check_quantity({name: getattr(revision, name) for name in INPUTS})
    revision.template = revision.snapshot = revision.submitted_by = revision.submitted_at = None
    revision.snapshot_sha256 = revision.psf_code = revision.engine_version = ""
    revision.save()
    return _move(job, S.DRAFT)


@_action
def revise(user: User, job: CuttingJob, lock_version: int, **changes: Any) -> CuttingJob:
    """An approved plan is never edited: recalculation starts revision n+1."""
    require(user, "create_jobs")
    job = _lock(job, lock_version, S.APPROVED, S.RELEASED, S.EXECUTED)
    current = job.current_revision
    values = {name: changes.get(name, getattr(current, name)) for name in INPUTS}
    _check_quantity(values)
    PlanRevision.objects.create(job=job, rev=current.rev + 1, **values)
    return _move(job, S.DRAFT)


@_action
def calculate_job(user: User, job: CuttingJob, lock_version: int) -> CuttingJob:
    require(user, "create_jobs")
    job = _lock(job, lock_version, S.DRAFT, S.CALCULATED)
    revision = job.current_revision
    built = build_plan(revision.product, revision.sheet, revision.strategy, revision.quantity,
                       revision.reject_allowance, job.unit, strict=True)
    revision.template, revision.psf_code = built.template, built.psf_code
    revision.engine_version = ENGINE_VERSION
    revision.snapshot = build_snapshot(revision, built)
    revision.snapshot_sha256 = digest(revision.snapshot)
    revision.save()
    return _move(job, S.CALCULATED)


@_action
def decide_trial(user: User, job: CuttingJob, lock_version: int, *, approve: bool, reason: str = "") -> CuttingJob:
    require(user, "approve_trial")
    job = _lock(job, lock_version, S.CALCULATED)
    revision = job.current_revision
    if revision.snapshot["plan"]["data_status"] != "computed":
        raise ServiceError("E-STATE", _("Seul un calepinage calculé demande un essai."))
    reason = reason if approve else _reason(reason)
    _decide(user, revision, Approval.Kind.TRIAL,
            Approval.Decision.APPROVED if approve else Approval.Decision.REJECTED, reason)
    return _move(job, S.CALCULATED)


@_action
def submit(user: User, job: CuttingJob, lock_version: int) -> CuttingJob:
    require(user, "submit_jobs")
    job = _lock(job, lock_version, S.CALCULATED)
    revision = job.current_revision
    _check_snapshot(revision)
    if revision.snapshot["plan"]["data_status"] == "computed":
        latest = revision.approvals.filter(
            kind=Approval.Kind.TRIAL,
            snapshot_sha256=revision.snapshot_sha256).order_by("-at").first()
        if not latest or latest.decision != Approval.Decision.APPROVED:
            raise ServiceError("E-TRIAL", _("Approbation d'essai requise."))
    revision.submitted_by, revision.submitted_at = user, timezone.now()
    revision.save()
    return _move(job, S.SUBMITTED)


@_action
def approve(user: User, job: CuttingJob, lock_version: int, reason: str = "") -> CuttingJob:
    """The Admin may approve straight from Calculated: the skipped submission (and trial
    for a computed layout) is recorded in their name."""
    require(user, "approve_jobs")
    job = _lock(job, lock_version, S.SUBMITTED, *((S.CALCULATED,) if is_admin(user) else ()))
    revision = job.current_revision
    if job.status == S.CALCULATED:
        _check_snapshot(revision)
        if revision.snapshot["plan"]["data_status"] == "computed":
            _decide(user, revision, Approval.Kind.TRIAL, Approval.Decision.APPROVED,
                    reason or str(_("Approbation directe de l'administrateur")))
        revision.submitted_by, revision.submitted_at = user, timezone.now()
    if revision.submitted_by_id == user.pk and role_of(user) != R.ADMIN:
        raise ServiceError("E-SELF", _("Vous ne pouvez pas approuver votre propre envoi."),
                           status=403)
    _check_snapshot(revision)
    _decide(user, revision, Approval.Kind.PLAN, Approval.Decision.APPROVED, reason)
    revision.approved_at = timezone.now()
    revision.save()
    return _move(job, S.APPROVED)


@_action
def reject(user: User, job: CuttingJob, lock_version: int, reason: str) -> CuttingJob:
    require(user, "approve_jobs")
    job = _lock(job, lock_version, S.SUBMITTED)
    _decide(user, job.current_revision, Approval.Kind.PLAN, Approval.Decision.REJECTED,
            _reason(reason))
    return _move(job, S.DRAFT)


@_action
def release(user: User, job: CuttingJob, lock_version: int) -> CuttingJob:
    require(user, "approve_jobs")
    job = _lock(job, lock_version, S.APPROVED)
    revision = job.current_revision
    _check_snapshot(revision)
    if not revision.psf_code:
        raise ServiceError("E-NOCODE", _("Code PSF absent : lancement impossible."))
    revision.released_at = timezone.now()
    revision.save()  # immutable from here on
    return _move(job, S.RELEASED)


@_action
def record_execution(user: User, job: CuttingJob, lock_version: int, *, sheets_cut: int, blanks_good: int,
                     blanks_rejected: int = 0, note: str="") -> CuttingJob:
    require(user, "record_execution")
    job = _lock(job, lock_version, S.RELEASED)
    ExecutionRecord.objects.create(
        revision=job.current_revision, operator=user, sheets_cut=sheets_cut,
        blanks_good=blanks_good, blanks_rejected=blanks_rejected, note=note)
    return _move(job, S.EXECUTED)


@_action
def cancel(user: User, job: CuttingJob, lock_version: int, reason: str) -> CuttingJob:
    job = _lock(job, lock_version, S.DRAFT)
    require(user, "view")
    if job.requester_id != user.pk and role_of(user) != R.ADMIN:
        raise ServiceError("E-ROLE", _("Réservé au créateur ou à l'administrateur."), status=403)
    if job.revisions.filter(released_at__isnull=False).exists():  # BR-08
        raise ServiceError("E-STATE", _("Une révision de ce travail est déjà lancée."))
    job.cancel_reason = _reason(reason)
    return _move(job, S.CANCELLED)
