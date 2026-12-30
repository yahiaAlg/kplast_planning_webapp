from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from django_stubs_ext import StrOrPromise

from typing import Any, NoReturn
from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.utils.translation import gettext_lazy as _

from core.context import journal_unlocked

USER = settings.AUTH_USER_MODEL


def length_field(label: StrOrPromise, **kw: Any) -> models.DecimalField:  # mm
    return models.DecimalField(label, max_digits=12, decimal_places=3, **kw)


def optional_length(label: StrOrPromise) -> models.DecimalField:
    return length_field(label, null=True, blank=True)


class TimeStampedModel(models.Model):
    created_at = models.DateTimeField(_("créé le"), auto_now_add=True)
    created_by = models.ForeignKey(USER, models.PROTECT, null=True, blank=True, editable=False,
                                   related_name="+", verbose_name=_("créé par"))
    updated_at = models.DateTimeField(_("modifié le"), auto_now=True)

    class Meta:
        abstract = True


class ReferenceModel(TimeStampedModel):
    class Status(models.TextChoices):
        DRAFT = "draft", _("Brouillon")
        ACTIVE = "active", _("Actif")
        ARCHIVED = "archived", _("Archivé")

    status = models.CharField(_("statut"), max_length=10, choices=Status, default=Status.DRAFT)
    version = models.PositiveIntegerField(_("version"), default=1)

    class Meta:
        abstract = True


class Profile(models.Model):
    class Role(models.TextChoices):
        ADMIN = "admin", _("Administrateur")
        METHODS = "methods", _("Bureau des méthodes")
        PLANNER = "planner", _("Planificateur")
        PURCHASING = "purchasing", _("Achats")
        OPERATOR = "operator", _("Opérateur")
        MANAGER = "manager", _("Responsable de production")
        VIEWER = "viewer", _("Lecteur")

    class Theme(models.TextChoices):
        SYSTEM = "system", _("Système")
        LIGHT = "light", _("Clair")
        DARK = "dark", _("Sombre")

    class DisplayMode(models.TextChoices):  # FS §11.5
        SIMPLE = "simple", _("Simplifié")
        TECHNICAL = "technical", _("Technique")

    user = models.OneToOneField(USER, models.CASCADE, related_name="profile")
    role = models.CharField(_("rôle"), max_length=12, choices=Role, default=Role.VIEWER)
    theme = models.CharField(_("thème"), max_length=6, choices=Theme, default=Theme.SYSTEM)
    # Empty until the user chooses: the role then decides.
    display_mode = models.CharField(_("mode d'affichage"), max_length=9, choices=DisplayMode,
                                    blank=True)

    @property
    def effective_display_mode(self) -> str:
        if self.display_mode:
            return self.display_mode
        simple = self.role in (self.Role.MANAGER, self.Role.VIEWER)
        return self.DisplayMode.SIMPLE if simple else self.DisplayMode.TECHNICAL

    def __str__(self) -> str:
        return f"{self.user} ({self.get_role_display()})"


class CompanyInformation(models.Model):
    """Singleton (pk=1): identity, fiscal and legal data printed on documents."""
    legal_name = models.CharField(_("raison sociale"), max_length=200, blank=True)
    trade_name = models.CharField(_("nom commercial"), max_length=200, blank=True)
    legal_form = models.CharField(_("forme juridique"), max_length=50, blank=True)
    share_capital = models.DecimalField(_("capital social (DZD)"), max_digits=16, decimal_places=2,
                                        null=True, blank=True)
    address = models.TextField(_("adresse"), blank=True)
    city = models.CharField(_("commune"), max_length=100, blank=True)
    wilaya = models.CharField(_("wilaya"), max_length=100, blank=True)
    postal_code = models.CharField(_("code postal"), max_length=10, blank=True)
    country = models.CharField(_("pays"), max_length=60, default="Algérie")
    phone = models.CharField(_("téléphone"), max_length=50, blank=True)
    fax = models.CharField(_("fax"), max_length=50, blank=True)
    email = models.EmailField(_("e-mail"), blank=True)
    website = models.URLField(_("site web"), blank=True)
    logo = models.ImageField(_("logo"), upload_to="company/", blank=True)
    rc_number = models.CharField(_("registre du commerce (RC)"), max_length=50, blank=True)
    nif = models.CharField(_("NIF"), max_length=30, blank=True)
    nis = models.CharField(_("NIS"), max_length=30, blank=True)
    tax_article = models.CharField(_("article d'imposition (AI)"), max_length=30, blank=True)
    tax_office = models.CharField(_("centre des impôts"), max_length=150, blank=True)
    vat_registered = models.BooleanField(_("assujetti à la TVA"), default=True)
    vat_rate = models.DecimalField(_("TVA normale (%)"), max_digits=5, decimal_places=2, default=19)
    vat_reduced_rate = models.DecimalField(_("TVA réduite (%)"), max_digits=5, decimal_places=2,
                                           default=9)
    bank_name = models.CharField(_("banque"), max_length=150, blank=True)
    rib = models.CharField(_("RIB"), max_length=30, blank=True)
    updated_at = models.DateTimeField(_("modifié le"), auto_now=True)

    class Meta:
        verbose_name = verbose_name_plural = _("informations de l'entreprise")
        constraints = [models.CheckConstraint(condition=models.Q(pk=1), name="company_singleton")]

    def save(self, *args: Any, **kwargs: Any) -> None:
        self.pk = 1
        kwargs.pop("force_insert", None)
        if self._state.adding and type(self).objects.filter(pk=1).exists():
            self._state.adding = False
        super().save(*args, **kwargs)

    def delete(self, *args: Any, **kwargs: Any) -> NoReturn:
        raise ValidationError(_("Cet enregistrement ne peut pas être supprimé."))

    @classmethod
    def load(cls) -> CompanyInformation:
        return cls.objects.get_or_create(pk=1)[0]

    def __str__(self) -> str:
        return self.legal_name or str(self._meta.verbose_name)


class PurgeLock(models.Model):
    """A row exists only inside a confirmed administrator deletion (core.records); the
    database lock on released revisions steps aside while it does."""


class AppendOnlyQuerySet(models.QuerySet):
    def update(self, **kwargs: Any) -> int:
        if not journal_unlocked.get():
            raise ValidationError(_("Le journal d'audit est en ajout seul."))
        return super().update(**kwargs)

    def delete(self) -> tuple[int, dict[str, int]]:
        if not journal_unlocked.get():
            raise ValidationError(_("Le journal d'audit est en ajout seul."))
        return super().delete()


class AuditLog(models.Model):
    user = models.ForeignKey(USER, models.PROTECT, null=True, blank=True, related_name="+")
    action = models.CharField(_("action"), max_length=40)
    entity = models.CharField(_("entité"), max_length=100)
    entity_id = models.CharField(_("identifiant"), max_length=40, blank=True)
    before = models.JSONField(_("avant"), null=True, blank=True)
    after = models.JSONField(_("après"), null=True, blank=True)
    at = models.DateTimeField(_("date"), auto_now_add=True, db_index=True)

    objects = AppendOnlyQuerySet.as_manager()

    class Meta:
        ordering = ["-at"]
        indexes = [models.Index(fields=["entity", "entity_id"])]

    def save(self, *args: Any, **kwargs: Any) -> None:
        if not self._state.adding and not journal_unlocked.get():
            raise ValidationError(_("Le journal d'audit est en ajout seul."))
        super().save(*args, **kwargs)

    def delete(self, *args: Any, **kwargs: Any) -> tuple[int, dict[str, int]]:
        if not journal_unlocked.get():
            raise ValidationError(_("Le journal d'audit est en ajout seul."))
        return super().delete(*args, **kwargs)
