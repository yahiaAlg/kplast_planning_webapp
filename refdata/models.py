from __future__ import annotations

from typing import Any
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.core.validators import RegexValidator
from django.db import models
from django.db.models import Q
from django.utils.translation import gettext_lazy as _

from core.permissions import admin_acting
from core.models import ReferenceModel, TimeStampedModel, length_field, optional_length

STEEL_DENSITY = Decimal("7850")  # kg/m³ (A-1)


class Nature(models.TextChoices):
    TINPLATE = "1", _("Fer blanc EN 10202")
    ECCS = "2", _("Fer chromé (ECCS/TFS) EN 10202")


class Strategy(models.TextChoices):
    FLAN_GUILLOTINE = "FLAN_GUILLOTINE", _("Coupe de flans")
    STAGGERED_SCROLL = "STAGGERED_SCROLL", _("Quinconce, bord zig-zag")
    STAGGERED_RECT = "STAGGERED_RECT", _("Quinconce, feuille droite")
    STRAIGHT_GRID = "STRAIGHT_GRID", _("Grille droite")


class CatalogueVersion(TimeStampedModel):
    number = models.PositiveIntegerField(_("numéro"), unique=True)
    published_at = models.DateTimeField(_("publiée le"), null=True, blank=True)
    notes = models.TextField(_("notes"), blank=True)

    class Meta:
        ordering = ["-number"]

    def __str__(self) -> str:
        return f"v{self.number}"


class CatalogueEntry(TimeStampedModel):
    """Dictionary row; frozen once its catalogue version is published."""
    version = models.ForeignKey(CatalogueVersion, models.PROTECT, related_name="%(class)ss")

    class Meta:
        abstract = True

    def _check_open(self) -> None:
        if self.version.published_at and not admin_acting():
            raise ValidationError(_("Version publiée : lecture seule."))

    def clean(self) -> None:
        if self.version_id:
            self._check_open()

    def save(self, *args: Any, **kwargs: Any) -> None:
        self._check_open()
        super().save(*args, **kwargs)

    def delete(self, *args: Any, **kwargs: Any) -> tuple[int, dict[str, int]]:
        self._check_open()
        return super().delete(*args, **kwargs)


class DimensionCode(CatalogueEntry):
    code = models.CharField(_("code"), max_length=2,
                            validators=[RegexValidator(r"^(0[1-9]|1[0-9]|20)$")])
    label = models.CharField(_("libellé"), max_length=60)
    thickness = optional_length(_("épaisseur"))
    first = optional_length(_("première dimension"))
    second = optional_length(_("seconde dimension"))

    class Meta:
        ordering = ["version", "code"]
        constraints = [models.UniqueConstraint(fields=["version", "code"], name="uniq_dim_code")]

    def __str__(self) -> str:
        return f"{self.code} — {self.label}"


class CutReference(CatalogueEntry):
    class RefType(models.TextChoices):
        FLAN = "1", _("Flan")
        DISC = "2", _("Disque")

    ref_type = models.CharField(_("type"), max_length=1, choices=RefType)
    cut = models.CharField(_("coupe"), max_length=2, validators=[RegexValidator(r"^[0-4]\d$")])
    label_fr = models.CharField(_("libellé"), max_length=100)

    class Meta:
        ordering = ["version", "cut"]
        constraints = [models.UniqueConstraint(fields=["version", "cut"], name="uniq_cut_ref")]

    def clean(self) -> None:
        super().clean()
        if not (self.cut or "").isdigit():
            return
        low, high = (1, 10) if self.ref_type == self.RefType.FLAN else (20, 49)
        if not low <= int(self.cut) <= high:
            raise ValidationError({"cut": _("Code hors de la plage du type de référence.")})

    @property
    def part_kind(self) -> str:
        if self.ref_type == self.RefType.FLAN:
            return "body"
        return {"2": "drd", "3": "end", "4": "eoe"}.get(self.cut[:1], "")

    def __str__(self) -> str:
        return f"{self.cut} — {self.label_fr}"


class SourceDocument(ReferenceModel):
    number = models.CharField(_("numéro"), max_length=60)
    title = models.CharField(_("titre"), max_length=200)
    revision = models.CharField(_("révision"), max_length=20, blank=True)
    date = models.DateField(_("date"), null=True, blank=True)
    file = models.FileField(_("fichier"), upload_to="drawings/", blank=True)
    preview = models.ImageField(_("aperçu"), upload_to="drawings/previews/", blank=True)

    class Meta:
        ordering = ["number"]
        constraints = [models.UniqueConstraint(fields=["number", "revision"], name="uniq_doc_rev")]

    def __str__(self) -> str:
        return f"{self.number} ({self.revision or '—'})"


class Sheet(ReferenceModel):
    class Profile(models.TextChoices):
        RECT = "rect", _("Rectangulaire")
        SCROLL = "scroll", _("Zig-zag")

    class RollingDirection(models.TextChoices):
        LENGTH = "length", _("Parallèle à la longueur")
        WIDTH = "width", _("Parallèle à la largeur")

    internal_id = models.CharField(_("identifiant"), max_length=20, unique=True)
    dimension_code = models.ForeignKey(DimensionCode, models.PROTECT, null=True, blank=True,
                                       related_name="sheets")
    nature = models.CharField(_("nature"), max_length=1, choices=Nature)
    grade = models.CharField(_("nuance / trempe"), max_length=40, blank=True)
    thickness = length_field(_("épaisseur"))
    profile = models.CharField(_("profil"), max_length=6, choices=Profile)
    width = optional_length(_("largeur SW"))
    length = optional_length(_("longueur SL"))
    height = optional_length(_("hauteur H"))
    mean_width = optional_length(_("largeur moyenne Ws"))
    bounding_width = optional_length(_("largeur hors tout B"))
    scroll_depth = optional_length(_("profondeur zig-zag d"))
    rolling_direction = models.CharField(_("sens de laminage"), max_length=6,
                                         choices=RollingDirection, blank=True)
    source_document = models.ForeignKey(SourceDocument, models.PROTECT, null=True, blank=True,
                                        related_name="sheets")

    class Meta:
        ordering = ["internal_id"]
        constraints = [models.CheckConstraint(
            condition=Q(profile="rect", width__gt=0, width__isnull=False,
                        length__gt=0, length__isnull=False)
            | Q(profile="scroll", height__gt=0, height__isnull=False,
                mean_width__gt=0, mean_width__isnull=False),
            name="sheet_profile_dimensions")]

    @property
    def area_mm2(self) -> Decimal:
        """SW × SL, or Ws × H for scroll sheets (BR-07)."""
        if self.profile == self.Profile.SCROLL:
            return self.mean_width * self.height
        return self.width * self.length

    @property
    def mass_kg(self) -> Decimal:
        return self.area_mm2 * self.thickness * STEEL_DENSITY * Decimal("1e-9")

    def __str__(self) -> str:
        return self.internal_id


class CuttingProduct(ReferenceModel):
    class Geometry(models.TextChoices):
        RECTANGLE = "rectangle", _("Rectangle")
        DISC = "disc", _("Disque")

    class Role(models.TextChoices):
        BODY = "body", _("Corps")
        BOTTOM = "bottom", _("Fond")
        TOP = "top", _("Couvercle")
        TAB = "tab", _("Languette")

    code = models.CharField(_("code"), max_length=20, unique=True)
    geometry = models.CharField(_("géométrie"), max_length=10, choices=Geometry)
    role = models.CharField(_("rôle"), max_length=6, choices=Role)
    cut_reference = models.ForeignKey(CutReference, models.PROTECT, related_name="products")
    diameter = optional_length(_("diamètre"))
    can_height = optional_length(_("hauteur boîte"))
    welding_height = optional_length(_("Hw"))
    blank_length = optional_length(_("BBL"))
    inside_diameter = optional_length(_("Ds"))
    blank_diameter = optional_length(_("diamètre du flan D"))
    cans_per_blank = models.PositiveSmallIntegerField(_("boîtes par flan"), default=1)
    reserve_band = length_field(_("réserve de soudure"), default=Decimal("2.5"))
    overlap_info = optional_length(_("recouvrement (information)"))
    default_reject_allowance = models.DecimalField(_("taux de rebut par défaut"), max_digits=6,
                                                   decimal_places=5, null=True, blank=True)
    source_document = models.ForeignKey(SourceDocument, models.PROTECT, null=True, blank=True,
                                        related_name="products")

    class Meta:
        ordering = ["code"]
        constraints = [
            models.CheckConstraint(
                condition=Q(geometry="rectangle", welding_height__isnull=False,
                            blank_length__isnull=False)
                | Q(geometry="disc", blank_diameter__isnull=False),
                name="product_geometry_dimensions"),
            models.CheckConstraint(condition=Q(cans_per_blank__gte=1), name="product_cans_gte_1"),
        ]

    def __str__(self) -> str:
        return self.code


class LayoutTemplate(ReferenceModel):
    class Validation(models.TextChoices):
        DRAWING = "drawing", _("Validé sur plan")
        COMPUTED = "computed", _("Calculé")

    product = models.ForeignKey(CuttingProduct, models.PROTECT, related_name="templates")
    sheet = models.ForeignKey(Sheet, models.PROTECT, related_name="templates")
    strategy = models.CharField(_("stratégie"), max_length=20, choices=Strategy)
    t1 = optional_length(_("T1"))
    t2 = optional_length(_("T2"))
    web = optional_length(_("toile g"))
    margin_side = optional_length(_("marge latérale"))
    margin_top = optional_length(_("marge haute"))
    min_edge_clearance = optional_length(_("dégagement minimal au bord"))
    scroll_depth = optional_length(_("profondeur zig-zag"))
    n = models.PositiveIntegerField(_("bandes n"), null=True, blank=True)
    m = models.PositiveIntegerField(_("flans par bande m"), null=True, blank=True)
    columns = models.PositiveIntegerField(_("colonnes"), null=True, blank=True)
    rows = models.PositiveIntegerField(_("rangées"), null=True, blank=True)
    expected_count = models.PositiveIntegerField(_("pièces attendues"), null=True, blank=True)
    drawing = models.ForeignKey(SourceDocument, models.PROTECT, null=True, blank=True,
                                related_name="templates")
    revision = models.CharField(_("révision du plan"), max_length=20, blank=True)
    validation = models.CharField(_("validation"), max_length=8, choices=Validation,
                                  default=Validation.COMPUTED)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["product", "sheet", "strategy", "version"],
                                    name="uniq_template"),
            models.CheckConstraint(
                condition=Q(validation="computed")
                | Q(drawing__isnull=False, expected_count__isnull=False),
                name="template_drawing_proof"),
        ]

    def __str__(self) -> str:
        return f"{self.product} / {self.sheet} / {self.strategy} v{self.version}"


class Compatibility(TimeStampedModel):
    """A decision on a product/sheet pair. No row means "automatic": the active layout
    templates decide (refdata.compatibility)."""
    class State(models.TextChoices):
        ALLOWED = "allowed", _("Autorisé")
        BLOCKED = "blocked", _("Bloqué")

    product = models.ForeignKey(CuttingProduct, models.CASCADE, related_name="compatibilities")
    sheet = models.ForeignKey(Sheet, models.CASCADE, related_name="compatibilities")
    state = models.CharField(_("décision"), max_length=7, choices=State)

    class Meta:
        verbose_name = _("compatibilité")
        ordering = ["product__code", "sheet__internal_id"]
        constraints = [models.UniqueConstraint(fields=["product", "sheet"], name="uniq_compat")]

    def __str__(self) -> str:
        return f"{self.product} / {self.sheet} : {self.get_state_display()}"


class CanFormat(ReferenceModel):
    class Type(models.TextChoices):
        THREE_PIECE = "3P", _("3 pièces")
        TWO_PIECE = "2P", _("2 pièces (DRD)")

    name = models.CharField(_("nom"), max_length=60, unique=True)
    type = models.CharField(_("type"), max_length=2, choices=Type)
    line_speed = models.DecimalField(_("cadence (boîtes/min)"), max_digits=10, decimal_places=2,
                                     null=True, blank=True)

    def __str__(self) -> str:
        return self.name


class FormatPart(TimeStampedModel):
    class Source(models.TextChoices):
        STAMPED = "stamped", _("Découpé sur place")
        BOUGHT = "bought", _("Acheté")

    can_format = models.ForeignKey(CanFormat, models.CASCADE, related_name="parts")
    role = models.CharField(_("rôle"), max_length=6, choices=CuttingProduct.Role)
    product = models.ForeignKey(CuttingProduct, models.PROTECT, null=True, blank=True,
                                related_name="format_parts")
    source = models.CharField(_("approvisionnement"), max_length=7, choices=Source)
    diameter = optional_length(_("diamètre (pièce achetée)"))

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["can_format", "role"], name="uniq_format_role"),
            models.CheckConstraint(condition=Q(source="bought") | Q(product__isnull=False),
                                   name="stamped_part_has_product"),
        ]

    def clean(self) -> None:
        if (self.can_format_id and self.role == CuttingProduct.Role.BOTTOM
                and self.can_format.type == CanFormat.Type.TWO_PIECE):
            raise ValidationError(_("Un format 2 pièces n'a pas de fond séparé."))

    def __str__(self) -> str:
        return f"{self.can_format} — {self.get_role_display()}"


class RegisterItem(TimeStampedModel):
    class Status(models.TextChoices):
        OPEN = "open", _("Ouvert")
        RESOLVED = "resolved", _("Résolu")

    ref = models.CharField(_("référence"), max_length=8, unique=True,
                           validators=[RegexValidator(r"^V-\d{2,}$")])
    source = models.CharField(_("source"), max_length=200)
    location = models.CharField(_("emplacement"), max_length=200, blank=True)
    original = models.TextField(_("valeur d'origine"), blank=True)
    conflicting = models.TextField(_("valeur contradictoire"), blank=True)
    impact = models.TextField(_("impact"), blank=True)
    applied = models.TextField(_("valeur appliquée"), blank=True)
    decision = models.TextField(_("décision"), blank=True)
    status = models.CharField(_("statut"), max_length=8, choices=Status, default=Status.OPEN)
    sheets = models.ManyToManyField(Sheet, blank=True, related_name="register_items")
    products = models.ManyToManyField(CuttingProduct, blank=True, related_name="register_items")

    class Meta:
        ordering = ["ref"]

    def __str__(self) -> str:
        return self.ref
