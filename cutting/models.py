from __future__ import annotations

from typing import cast

from typing import Any
from django.core.exceptions import ValidationError
from django.db import models, transaction
from django.db.models import Q
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from core.context import purge_flag
from core.models import USER, TimeStampedModel
from refdata.models import CuttingProduct, FormerCode, LayoutTemplate, PsfEntry, Sheet, Strategy


class JobSequence(models.Model):
    year = models.PositiveIntegerField(unique=True)
    last = models.PositiveIntegerField(default=0)

    @classmethod
    @transaction.atomic
    def next_number(cls) -> str:
        year = timezone.localdate().year
        cls.objects.get_or_create(year=year)
        row = cls.objects.select_for_update().get(year=year)
        row.last += 1
        row.save(update_fields=["last"])
        return f"CJ-{year}-{row.last:04d}"


class CuttingJob(TimeStampedModel):
    class Status(models.TextChoices):
        DRAFT = "draft", _("Brouillon")
        CALCULATED = "calculated", _("Calculé")
        SUBMITTED = "submitted", _("Soumis")
        APPROVED = "approved", _("Approuvé")
        RELEASED = "released", _("Lancé")
        EXECUTED = "executed", _("Exécuté")
        SUPERSEDED = "superseded", _("Remplacé")
        CANCELLED = "cancelled", _("Annulé")

    class Unit(models.TextChoices):
        CANS = "cans", _("Boîtes")
        BLANKS = "blanks", _("Flans")

    number = models.CharField(_("numéro"), max_length=14, unique=True, editable=False)
    requester = models.ForeignKey(USER, models.PROTECT, related_name="cutting_jobs")
    unit = models.CharField(_("unité"), max_length=6, choices=Unit, default=Unit.BLANKS)
    status = models.CharField(_("statut"), max_length=10, choices=Status, default=Status.DRAFT,
                              db_index=True)
    cancel_reason = models.TextField(_("motif d'annulation"), blank=True)
    lock_version = models.PositiveIntegerField(default=0, editable=False)

    class Meta:
        ordering = ["-created_at"]

    def save(self, *args: Any, **kwargs: Any) -> None:
        if not self.number:
            self.number = JobSequence.next_number()
        super().save(*args, **kwargs)

    @property
    def current_revision(self) -> PlanRevision:  # a job is created with revision 1
        return cast(PlanRevision, self.revisions.order_by("-rev").first())

    def __str__(self) -> str:
        return self.number


class RevisionQuerySet(models.QuerySet):
    def update(self, **kwargs: Any) -> int:
        if not purge_flag.get() and self.filter(released_at__isnull=False).exists():
            raise ValidationError(_("Un plan lancé est immuable."))
        return super().update(**kwargs)


class PlanRevision(TimeStampedModel):
    job = models.ForeignKey(CuttingJob, models.PROTECT, related_name="revisions")
    rev = models.PositiveIntegerField(_("révision"), default=1)
    product = models.ForeignKey(CuttingProduct, models.PROTECT, related_name="revisions")
    sheet = models.ForeignKey(Sheet, models.PROTECT, related_name="revisions")
    # Empty for a computed alternative that has no stored template.
    template = models.ForeignKey(LayoutTemplate, models.PROTECT, null=True, blank=True,
                                 related_name="revisions")
    strategy = models.CharField(_("stratégie"), max_length=20, choices=Strategy)
    quantity = models.PositiveBigIntegerField(_("quantité"))
    reject_allowance = models.DecimalField(_("taux de rebut"), max_digits=6, decimal_places=5,
                                           default=0)
    psf_code = models.CharField(_("code PSF"), max_length=9, blank=True)
    snapshot = models.JSONField(_("cliché figé"), null=True, blank=True)
    snapshot_sha256 = models.CharField(max_length=64, blank=True)
    engine_version = models.CharField(_("version moteur"), max_length=20, blank=True)
    submitted_by = models.ForeignKey(USER, models.PROTECT, null=True, blank=True, related_name="+")
    submitted_at = models.DateTimeField(null=True, blank=True)
    approved_at = models.DateTimeField(null=True, blank=True)
    released_at = models.DateTimeField(null=True, blank=True)

    objects = RevisionQuerySet.as_manager()

    class Meta:
        ordering = ["job", "-rev"]
        constraints = [
            models.UniqueConstraint(fields=["job", "rev"], name="uniq_job_rev"),
            models.CheckConstraint(condition=Q(quantity__gt=0), name="rev_quantity_gt_0"),
            models.CheckConstraint(condition=Q(reject_allowance__gte=0), name="rev_reject_gte_0"),
            models.CheckConstraint(condition=Q(released_at__isnull=True) | ~Q(psf_code=""),
                                   name="release_needs_psf"),
        ]

    def _check_mutable(self) -> None:
        if not purge_flag.get() and self.pk and type(self).objects.filter(pk=self.pk, released_at__isnull=False).exists():
            raise ValidationError(_("Un plan lancé est immuable."))

    def save(self, *args: Any, **kwargs: Any) -> None:
        self._check_mutable()
        super().save(*args, **kwargs)

    def delete(self, *args: Any, **kwargs: Any) -> tuple[int, dict[str, int]]:
        self._check_mutable()
        return super().delete(*args, **kwargs)

    @property
    def frozen(self) -> dict[str, Any]:
        """The snapshot of a calculated revision, for the places that require one."""
        if self.snapshot is None:
            raise ValueError(f"{self}: not calculated")
        return self.snapshot

    @property
    def is_superseded(self) -> bool:
        return self.released_at is not None and self.job.revisions.filter(
            rev__gt=self.rev, released_at__isnull=False).exists()

    def __str__(self) -> str:
        return f"{self.job} rev {self.rev}"


class Approval(TimeStampedModel):
    class Kind(models.TextChoices):
        PLAN = "plan", _("Plan")
        TRIAL = "trial", _("Essai")

    class Decision(models.TextChoices):
        APPROVED = "approved", _("Approuvé")
        REJECTED = "rejected", _("Rejeté")

    revision = models.ForeignKey(PlanRevision, models.PROTECT, related_name="approvals")
    kind = models.CharField(_("nature"), max_length=5, choices=Kind)
    decision = models.CharField(_("décision"), max_length=8, choices=Decision)
    user = models.ForeignKey(USER, models.PROTECT, related_name="+")
    reason = models.TextField(_("motif"), blank=True)
    at = models.DateTimeField(_("date"), default=timezone.now)
    # What was decided on: a recalculation invalidates an earlier trial approval.
    snapshot_sha256 = models.CharField(max_length=64, blank=True)

    class Meta:
        ordering = ["at"]
        constraints = [models.CheckConstraint(
            condition=Q(decision="approved") | ~Q(reason=""), name="rejection_needs_reason")]

    def __str__(self) -> str:
        return f"{self.revision} — {self.get_kind_display()} {self.get_decision_display()}"


class ExecutionRecord(TimeStampedModel):
    revision = models.ForeignKey(PlanRevision, models.PROTECT, related_name="executions")
    sheets_cut = models.PositiveIntegerField(_("feuilles coupées"))
    blanks_good = models.PositiveBigIntegerField(_("flans bons"))
    blanks_rejected = models.PositiveBigIntegerField(_("flans rebutés"), default=0)
    operator = models.ForeignKey(USER, models.PROTECT, related_name="+")
    at = models.DateTimeField(_("date"), default=timezone.now)
    note = models.TextField(_("observation"), blank=True)

    class Meta:
        ordering = ["-at"]

    def __str__(self) -> str:
        return f"{self.revision} — {self.sheets_cut}"


# --- Production orders (FS 3.3). Own tables: altering cutting_planrevision would drop its
# SQLite triggers. -------------------------------------------------------------------------
def _released(revision_id: int) -> bool:
    return not purge_flag.get() and PlanRevision.objects.filter(
        pk=revision_id, released_at__isnull=False).exists()


FROZEN = _("Un plan lancé est immuable.")


class OrderEntry(TimeStampedModel):
    """The PSF entry a revision was ordered from."""
    revision = models.OneToOneField(PlanRevision, models.CASCADE, related_name="entry_link")
    entry = models.ForeignKey(PsfEntry, models.PROTECT, related_name="orders",
                              verbose_name=_("entrée PSF"))

    class Meta:
        verbose_name = _("entrée d'un ordre")
        verbose_name_plural = _("entrées des ordres")
        ordering = ["pk"]

    def save(self, *args: Any, **kwargs: Any) -> None:
        if _released(self.revision_id):
            raise ValidationError(FROZEN)
        super().save(*args, **kwargs)

    def delete(self, *args: Any, **kwargs: Any) -> tuple[int, dict[str, int]]:
        if _released(self.revision_id):
            raise ValidationError(FROZEN)
        return super().delete(*args, **kwargs)

    def __str__(self) -> str:
        return f"{self.revision} → {self.entry}"


class CountUnblock(TimeStampedModel):
    """The Administrator's release despite a declared-count mismatch (FS §6.5), for one
    revision. Written once."""
    revision = models.OneToOneField(PlanRevision, models.CASCADE, related_name="count_unblock")
    reason = models.TextField(_("motif"))
    user = models.ForeignKey(USER, models.PROTECT, related_name="+")
    at = models.DateTimeField(_("date"), default=timezone.now)

    class Meta:
        verbose_name = _("déblocage")
        verbose_name_plural = _("déblocages")
        ordering = ["at"]
        constraints = [models.CheckConstraint(condition=~Q(reason=""),
                                              name="unblock_needs_reason")]

    def save(self, *args: Any, **kwargs: Any) -> None:
        if not purge_flag.get() and (not self._state.adding or _released(self.revision_id)):
            raise ValidationError(_("Un déblocage ne se modifie pas."))
        super().save(*args, **kwargs)

    def delete(self, *args: Any, **kwargs: Any) -> tuple[int, dict[str, int]]:
        if _released(self.revision_id):
            raise ValidationError(FROZEN)
        return super().delete(*args, **kwargs)

    def __str__(self) -> str:
        return f"{self.revision} — {self.reason}"


class DismissedNotice(TimeStampedModel):
    """"Garder l'ancien code" (FS §5.9): on an order, or on the entry when there is no revision."""
    former_code = models.ForeignKey(FormerCode, models.CASCADE, related_name="dismissals")
    revision = models.ForeignKey(PlanRevision, models.CASCADE, null=True, blank=True,
                                 related_name="dismissed_notices")
    user = models.ForeignKey(USER, models.PROTECT, related_name="+")
    at = models.DateTimeField(_("date"), default=timezone.now)

    class Meta:
        verbose_name = _("notice masquée")
        verbose_name_plural = _("notices masquées")
        ordering = ["at"]
        constraints = [
            models.UniqueConstraint(fields=["former_code"], condition=Q(revision__isnull=True),
                                    name="uniq_dismissal_entry"),
            models.UniqueConstraint(fields=["former_code", "revision"],
                                    condition=Q(revision__isnull=False),
                                    name="uniq_dismissal_order"),
        ]

    def __str__(self) -> str:
        return f"{self.revision or self.former_code.entry} — {self.former_code}"
