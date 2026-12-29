from __future__ import annotations

from typing import cast, Any
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.core.validators import RegexValidator
from django.db import models
from django.db.models import F, Q
from django.utils.translation import gettext_lazy as _

from core.permissions import admin_acting
from refdata import lists, workbook
from core.models import USER, ReferenceModel, TimeStampedModel, length_field, optional_length
from engine.match import DimensionSet
from engine.material import designation, sheet_width
from engine.types import EngineError

STEEL_DENSITY = Decimal("7850")  # kg/m³ (A-1)
RESERVED_VERSION = 0  # catalogue version holding proposed codes; never published


class Nature(models.TextChoices):
    TINPLATE = "1", _("Fer blanc EN 10202")
    ECCS = "2", _("Fer chromé (ECCS/TFS) EN 10202")


class Strategy(models.TextChoices):
    FLAN_GUILLOTINE = "FLAN_GUILLOTINE", _("Coupe de flans")
    STAGGERED_SCROLL = "STAGGERED_SCROLL", _("Quinconce, bord zig-zag")
    STAGGERED_RECT = "STAGGERED_RECT", _("Quinconce, feuille droite")
    STRAIGHT_GRID = "STRAIGHT_GRID", _("Grille droite")


class ListValue(TimeStampedModel):
    """An added value of an editable list (refdata.lists). Archived, not deleted."""
    list = models.CharField(_("liste"), max_length=10,
                            choices=[(k, v) for k, v in lists.TITLES.items()])
    code = models.CharField(_("code"), max_length=10)
    label = models.CharField(_("libellé"), max_length=40)
    base = models.CharField(_("calculé comme"), max_length=10)
    order = models.PositiveSmallIntegerField(_("ordre"), default=10)
    archived = models.BooleanField(_("archivée"), default=False)

    class Meta:
        verbose_name = _("valeur de liste")
        verbose_name_plural = _("valeurs de liste")
        ordering = ["list", "order", "label"]
        constraints = [
            models.UniqueConstraint(fields=["list", "code"], name="uniq_list_code"),
            models.UniqueConstraint(fields=["list", "label"], name="uniq_list_label")]

    def used_by(self) -> int:
        if self.list == lists.NATURE:
            return (Sheet.objects.filter(nature=self.code).count()
                    + RawMaterial.objects.filter(nature=self.code).count())
        if not self.pk:
            return 0
        if self.list == lists.PROFILE:
            return self.profile_sheets.count() + self.materials.count()
        return self.direction_sheets.count()

    def __str__(self) -> str:
        return self.label


def check_nature(value: str) -> None:
    if value not in dict(lists.nature_choices(keep=value)):
        raise ValidationError(_("Nature d'acier inconnue."))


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
                            validators=[RegexValidator(r"^(0[1-9]|[1-9][0-9])$")])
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

    class MarginMode(models.TextChoices):
        NONE = "none", _("Aucune")
        PERCENT = "percent", _("Pourcentage")
        BOTH = "both", _("Deux côtés")
        EACH = "each", _("Chaque côté")

    internal_id = models.CharField(_("identifiant"), max_length=20, unique=True)
    raw_material = models.ForeignKey("RawMaterial", models.PROTECT, null=True, blank=True,
                                     related_name="sheets", verbose_name=_("matière première"))
    # Coil side margins (FS §6.6); `both` stores the same value on each side.
    margin_mode = models.CharField(_("mode de marge"), max_length=7, choices=MarginMode,
                                   default=MarginMode.NONE)
    margin_percent = models.DecimalField(_("marge (%)"), max_digits=6, decimal_places=3,
                                         null=True, blank=True)
    margin_left = length_field(_("marge gauche"), default=Decimal(0))
    margin_right = length_field(_("marge droite"), default=Decimal(0))
    dimension_code = models.ForeignKey(DimensionCode, models.PROTECT, null=True, blank=True,
                                       related_name="sheets")
    nature = models.CharField(_("nature"), max_length=1, validators=[check_nature])
    grade = models.CharField(_("nuance / trempe"), max_length=40, blank=True)
    thickness = length_field(_("épaisseur"))
    profile = models.CharField(_("profil"), max_length=6, choices=Profile)
    # Name of an added value; `profile` and `rolling_direction` keep what it is calculated as.
    profile_value = models.ForeignKey(ListValue, models.PROTECT, null=True, blank=True,
                                      editable=False, related_name="profile_sheets")
    width = optional_length(_("largeur SW"))
    length = optional_length(_("longueur SL"))
    height = optional_length(_("hauteur H"))
    mean_width = optional_length(_("largeur moyenne Ws"))
    bounding_width = optional_length(_("largeur hors tout B"))
    scroll_depth = optional_length(_("profondeur zig-zag d"))
    rolling_direction = models.CharField(_("sens de laminage"), max_length=6,
                                         choices=RollingDirection, blank=True)
    direction_value = models.ForeignKey(ListValue, models.PROTECT, null=True, blank=True,
                                        editable=False, related_name="direction_sheets")
    source_document = models.ForeignKey(SourceDocument, models.PROTECT, null=True, blank=True,
                                        related_name="sheets")

    class Meta:
        ordering = ["internal_id"]
        constraints = [
            models.CheckConstraint(
                condition=Q(profile="rect", width__gt=0, width__isnull=False,
                            length__gt=0, length__isnull=False)
                | Q(profile="scroll", height__gt=0, height__isnull=False,
                    mean_width__gt=0, mean_width__isnull=False),
                name="sheet_profile_dimensions"),
            models.CheckConstraint(
                condition=Q(margin_left__gte=0, margin_right__gte=0)
                & (Q(margin_percent__isnull=True)
                   | Q(margin_percent__gte=0, margin_percent__lt=100)),
                name="sheet_margins"),
        ]

    def get_nature_display(self) -> str:
        return lists.label(lists.NATURE, self.nature)

    def get_profile_display(self) -> str:  # type: ignore[no-redef]
        if self.profile_value:
            return self.profile_value.label
        return lists.label(lists.PROFILE, self.profile)

    def get_rolling_direction_display(self) -> str:  # type: ignore[no-redef]
        if self.direction_value:
            return self.direction_value.label
        return lists.label(lists.DIRECTION, self.rolling_direction)

    def clean(self) -> None:
        check_entry_dimensions(sheet=self)
        self._check_margins()
        self._check_article()

    def _check_margins(self) -> None:
        mode, percent = self.margin_mode, self.margin_percent
        left, right = Decimal(self.margin_left or 0), Decimal(self.margin_right or 0)
        stray = {self.MarginMode.NONE: percent is not None or left or right,
                 self.MarginMode.PERCENT: left or right,
                 self.MarginMode.BOTH: percent is not None or left != right,
                 self.MarginMode.EACH: percent is not None}
        if any(bad for key, bad in stray.items() if key == mode):
            raise ValidationError(_("Les marges saisies ne correspondent pas au mode choisi."))
        if mode == self.MarginMode.NONE:
            return
        material = self.raw_material
        if material is None or material.supply_form != RawMaterial.SupplyForm.COIL:
            raise ValidationError(_("Seule une feuille issue d'une bobine a des marges latérales."))
        try:
            sheet_width(Decimal(material.width), mode, percent, left, right)
        except EngineError:
            raise ValidationError(
                _("Les marges doivent être positives et laisser une largeur utile.")) from None

    def _check_article(self) -> None:
        """A sheet keeps its article's steel and size (FS §6.3, BR-24)."""
        material = self.raw_material
        if material is None or self.thickness is None:
            return
        scroll = self.profile == self.Profile.SCROLL
        coil = material.supply_form == RawMaterial.SupplyForm.COIL
        width = Decimal(material.width)
        if coil:
            width = sheet_width(width, self.margin_mode, self.margin_percent,
                                Decimal(self.margin_left or 0), Decimal(self.margin_right or 0))
        pairs = [(self.nature, material.nature),
                 (Decimal(self.thickness), Decimal(material.thickness)),
                 (self.height if scroll else self.width, width)]
        if not coil:
            pairs += [(self.profile, material.profile),
                      (self.mean_width if scroll else self.length, material.sheet_length),
                      (self.scroll_depth, material.scroll_depth)]
        if any(own != article for own, article in pairs):
            raise ValidationError(_(
                "La feuille doit garder la nature, l'épaisseur et les dimensions de sa "
                "matière première."))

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
        material = None if workbook.raw_of(self.internal_id) else self.raw_material
        if material and material.supply_form == RawMaterial.SupplyForm.BUNDLE:
            return material.designation
        scroll = self.profile == self.Profile.SCROLL
        return workbook.sheet_label(
            self.internal_id, self.nature, self.thickness,
            self.height if scroll else self.width, self.mean_width if scroll else self.length)


def check_article_code(value: str) -> None:
    """The single place for the company numbering rule of raw material articles (V-49).
    The rule is not received yet: any code is accepted."""


class RawMaterial(ReferenceModel):
    """What the plant has or buys (FS §6.3): a coil, or a bundle of cut sheets."""
    class SupplyForm(models.TextChoices):
        COIL = "coil", _("Bobine")
        BUNDLE = "bundle", _("Fardeau de feuilles")

    HS_CODES = {Nature.TINPLATE: "7210121000", Nature.ECCS: "7210501000"}
    BUNDLE_FIELDS = ("sheet_length", "profile", "scroll_depth", "sheets_per_bundle",
                     "declared_count", "declared_product")

    article_code = models.CharField(_("code article"), max_length=30, blank=True,
                                    validators=[check_article_code])
    supply_form = models.CharField(_("forme d'approvisionnement"), max_length=6,
                                   choices=SupplyForm)
    designation = models.CharField(_("désignation"), max_length=80, editable=False)
    description = models.CharField(_("description"), max_length=200, blank=True)
    nature = models.CharField(_("type d'acier"), max_length=1, validators=[check_nature])
    grade = models.CharField(_("nuance / trempe"), max_length=40, blank=True)
    thickness = length_field(_("épaisseur"))
    width = length_field(_("largeur"))
    sheet_length = optional_length(_("longueur de feuille"))
    profile = models.CharField(_("profil"), max_length=6, choices=Sheet.Profile, blank=True)
    profile_value = models.ForeignKey(ListValue, models.PROTECT, null=True, blank=True,
                                      editable=False, related_name="materials")
    scroll_depth = optional_length(_("profondeur zig-zag d"))
    sheets_per_bundle = models.PositiveIntegerField(_("feuilles par fardeau"), null=True,
                                                    blank=True)
    declared_count = models.PositiveIntegerField(_("pièces par feuille déclarées"), null=True,
                                                 blank=True)
    declared_product = models.ForeignKey("CuttingProduct", models.PROTECT, null=True, blank=True,
                                         related_name="declared_materials",
                                         verbose_name=_("pièce déclarée"))
    hs_code = models.CharField(_("code SH"), max_length=10, blank=True)

    class Meta:
        verbose_name = _("matière première")
        verbose_name_plural = _("matières premières")
        ordering = ["designation", "pk"]
        constraints = [
            models.UniqueConstraint(fields=["article_code"], condition=~Q(article_code=""),
                                    name="uniq_article_code"),
            models.CheckConstraint(
                condition=Q(supply_form="coil")
                | Q(sheet_length__isnull=False, sheet_length__gt=0),
                name="bundle_has_length"),
            models.CheckConstraint(condition=Q(thickness__gt=0, width__gt=0),
                                   name="raw_material_positive"),
        ]

    def get_nature_display(self) -> str:
        return lists.label(lists.NATURE, self.nature)

    def get_profile_display(self) -> str:  # type: ignore[no-redef]
        if self.profile_value:
            return self.profile_value.label
        return lists.label(lists.PROFILE, self.profile) if self.profile else ""

    def make_designation(self) -> str:
        length = self.sheet_length
        return designation(self.nature, self.supply_form, Decimal(str(self.thickness)),
                           Decimal(str(self.width)),
                           None if length is None else Decimal(str(length)),
                           type_name=lists.steel_word(self.nature))

    def clean(self) -> None:
        self.article_code = self.article_code.strip()
        errors: dict[str, Any] = {}
        positive = _("La valeur doit être positive.")
        for name in ("thickness", "width", "sheet_length", "scroll_depth", "sheets_per_bundle",
                     "declared_count"):
            value = getattr(self, name)
            if value is not None and value <= 0:
                errors[name] = positive
        if self.supply_form == self.SupplyForm.COIL:
            for name in self.BUNDLE_FIELDS:
                attribute = "declared_product_id" if name == "declared_product" else name
                if getattr(self, attribute) not in (None, ""):
                    errors[name] = _("Réservé aux fardeaux.")
        elif self.supply_form == self.SupplyForm.BUNDLE:
            required = _("Obligatoire pour un fardeau.")
            if self.sheet_length is None:
                errors["sheet_length"] = required
            if not self.profile:
                errors["profile"] = required
            if self.profile == Sheet.Profile.SCROLL and self.scroll_depth is None:
                errors["scroll_depth"] = required
            if self.profile == Sheet.Profile.RECT and self.scroll_depth is not None:
                errors["scroll_depth"] = _("Réservé au profil zig-zag.")
            if (self.declared_count is None) != (self.declared_product_id is None):
                name = "declared_count" if self.declared_count is None else "declared_product"
                errors[name] = _("Le nombre déclaré et sa pièce vont ensemble.")
        if errors:
            raise ValidationError(errors)
        self._check_linked_sheets()

    def _check_linked_sheets(self) -> None:
        if not self.pk or not self.sheets.exists():
            return
        stored = RawMaterial.objects.get(pk=self.pk)
        fixed = ("supply_form", "nature", "thickness", "width", "sheet_length", "profile",
                 "scroll_depth")
        if any(getattr(self, name) != getattr(stored, name) for name in fixed):
            raise ValidationError(_(
                "Des feuilles utilisent cet article : sa nature et ses dimensions sont figées."))

    def save(self, *args: Any, **kwargs: Any) -> None:
        self.designation = self.make_designation()
        self.hs_code = self.hs_code or self.HS_CODES.get(cast(Any, self.nature), "")
        fields = kwargs.get("update_fields")
        if fields is not None:
            kwargs["update_fields"] = {*fields, "designation", "hs_code"}
        super().save(*args, **kwargs)

    def __str__(self) -> str:
        text = f"{self.designation} — {self.get_supply_form_display()}"
        twins = RawMaterial.objects.filter(designation=self.designation).exclude(pk=self.pk)
        return f"{text} — {self.grade}" if self.grade and twins.exists() else text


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

    def clean(self) -> None:
        check_entry_dimensions(product=self)

    def __str__(self) -> str:
        if self.code.startswith(workbook.NEW_PREFIX):
            entry = self.psf_entries.order_by("pk").first()
            if entry:
                label = workbook.product_label(self.code, entry.article_code, entry.designation)
                height = self.can_height
                return label if height is None else f"{label} — h{Decimal(height).normalize():f}"
        return workbook.product_label(self.code)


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

    def clean(self) -> None:
        # The parameters are part of the entries that use this template (FS §5.6).
        before = LayoutTemplate.objects.filter(pk=self.pk).first() if self.pk else None
        names = ("strategy", "t1", "t2", "web", "margin_side", "margin_top",
                 "min_edge_clearance", "scroll_depth")
        if before and any(getattr(before, n) != getattr(self, n) for n in names):
            for entry in self.psf_entries.exclude(status=self.Status.ARCHIVED):
                check_entry_editable(entry)

    def __str__(self) -> str:
        return f"{self.product} / {self.sheet} / {self.strategy} v{self.version}"


def dimension_set(sheet: Sheet, product: CuttingProduct) -> DimensionSet:
    def number(value: Any) -> Any:  # None stays None; engine has no strict Optional
        return None if value in (None, "") else Decimal(str(value))

    scroll = sheet.profile == Sheet.Profile.SCROLL
    disc = product.geometry == CuttingProduct.Geometry.DISC
    part = product.cut_reference.part_kind

    def only(wanted: bool, value: Any) -> Any:
        return value if wanted else None

    return DimensionSet(
        nature=sheet.nature, thickness=number(sheet.thickness),
        sheet_width=number(sheet.height if scroll else sheet.width),
        sheet_length=number(sheet.mean_width if scroll else sheet.length),
        part=part, diameter=number(product.diameter),
        can_height=only(part in ("body", "drd"), number(product.can_height)),
        flan_height=only(not disc, number(product.welding_height)),
        flan_length=only(not disc, number(product.blank_length)),
        cans_per_blank=only(not disc, product.cans_per_blank),
        blank_diameter=only(disc, number(product.blank_diameter)))


class PsfEntry(ReferenceModel):
    """One confirmed dimensioning (FS §5.6). Its dimensions and technical parameters are those
    of its sheet, product and layout template; `fingerprint` is derived from them."""
    class Origin(models.TextChoices):
        DRAWING = "drawing", _("Plan technique")
        MANUAL = "manual", _("Saisie manuelle")

    # Stored as written for the listed products; derived for new entries (step 3a).
    article_code = models.CharField(_("code article"), max_length=9, blank=True)
    designation = models.CharField(_("désignation"), max_length=150)
    sheet = models.ForeignKey(Sheet, models.PROTECT, related_name="psf_entries")
    product = models.ForeignKey(CuttingProduct, models.PROTECT, related_name="psf_entries")
    template = models.ForeignKey(LayoutTemplate, models.PROTECT, null=True, blank=True,
                                 related_name="psf_entries")
    origin = models.CharField(_("origine"), max_length=7, choices=Origin, default=Origin.MANUAL)
    # Segments of the code still "proposé": not yet in a published catalogue (FS §5.8).
    proposed_dimension = models.BooleanField(_("code dimension proposé"), default=False)
    proposed_cut = models.BooleanField(_("référence de coupe proposée"), default=False)
    fingerprint = models.CharField(max_length=64, editable=False)
    validated_by = models.ForeignKey(USER, models.PROTECT, null=True, blank=True, editable=False,
                                     related_name="+", verbose_name=_("validé par"))
    validated_at = models.DateTimeField(_("validé le"), null=True, blank=True, editable=False)
    last_used_at = models.DateTimeField(_("dernière utilisation"), null=True, blank=True,
                                        editable=False)

    class Meta:
        verbose_name = _("entrée PSF")
        verbose_name_plural = _("entrées PSF")
        ordering = [F("last_used_at").desc(nulls_last=True), "designation", "pk"]
        constraints = [models.UniqueConstraint(
            fields=["fingerprint"], condition=~Q(status="archived"),
            name="uniq_entry_dimensions")]

    @property
    def raw_material(self) -> RawMaterial | None:
        """The article used first: the one of the entry's own sheet."""
        return self.sheet.raw_material

    def dimension_set(self) -> DimensionSet:
        return dimension_set(self.sheet, self.product)

    def in_approved_plan(self) -> bool:
        """Such an entry is not edited, only corrected (FS §5.6): an approved revision was
        ordered from it, or is on its own product and sheet."""
        return (self.orders.filter(revision__approved_at__isnull=False).exists()
                or self.product.revisions.filter(
                    sheet_id=self.sheet_id, approved_at__isnull=False).exists())

    def clean(self) -> None:
        if not (self.sheet_id and self.product_id):
            return
        template = self.template
        if template and (template.sheet_id != self.sheet_id
                         or template.product_id != self.product_id):
            raise ValidationError({"template": _("Le gabarit ne correspond pas à l'entrée.")})
        self.fingerprint = self.dimension_set().fingerprint()  # for the uniqueness check

    def save(self, *args: Any, **kwargs: Any) -> None:
        self.fingerprint = self.dimension_set().fingerprint()
        fields = kwargs.get("update_fields")
        if fields is not None:
            kwargs["update_fields"] = {*fields, "fingerprint"}
        super().save(*args, **kwargs)

    def __str__(self) -> str:
        height = self.product.can_height
        text = f"{self.article_code or _('proposé')} — {self.designation}"
        return text if height is None else f"{text} — h{Decimal(height).normalize():f}"


def check_entry_dimensions(sheet: Sheet | None = None,
                           product: CuttingProduct | None = None) -> None:
    """Refuse an edit that would give an entry the dimensions of another one."""
    record = sheet or product
    if record is None or not record.pk or (product and not product.cut_reference_id):
        return
    live = PsfEntry.objects.exclude(status=ReferenceModel.Status.ARCHIVED)
    for entry in live.filter(**({"sheet": record} if sheet else {"product": record})):
        value = dimension_set(sheet or entry.sheet, product or entry.product).fingerprint()
        # entry.sheet and entry.product are read again: they hold the values before the edit.
        if value != entry.dimension_set().fingerprint():
            check_entry_editable(entry)
        if live.exclude(pk=entry.pk).filter(fingerprint=value).exists():
            raise ValidationError(_("Ces dimensions sont déjà celles d'une autre entrée PSF."))


def check_entry_editable(entry: PsfEntry) -> None:
    """The Administrator keeps full edit rights (client request)."""
    if not admin_acting() and entry.in_approved_plan():
        raise ValidationError(_(
            "L'entrée PSF %s est utilisée par un plan approuvé : corrigez-la, ce qui crée une "
            "nouvelle entrée.") % entry)


class FormerCode(TimeStampedModel):
    """A code an entry carried before a shift (FS §5.9); it stays valid."""
    entry = models.ForeignKey(PsfEntry, models.CASCADE, related_name="former_codes")
    code = models.CharField(_("ancien code"), max_length=9, db_index=True)
    # The last published version under which the entry held this code.
    catalogue_version = models.ForeignKey(CatalogueVersion, models.PROTECT,
                                          related_name="former_codes")

    class Meta:
        verbose_name = _("ancien code")
        verbose_name_plural = _("anciens codes")
        ordering = ["entry", "catalogue_version__number"]
        constraints = [models.UniqueConstraint(
            fields=["entry", "code", "catalogue_version"], name="uniq_former_code")]

    def __str__(self) -> str:
        return f"{self.code} ({self.catalogue_version})"


class LayoutVariant(TimeStampedModel):
    """Same entry and code, other parameters on one bundle article (FS §6.5)."""
    entry = models.ForeignKey(PsfEntry, models.CASCADE, related_name="variants")
    raw_material = models.ForeignKey(RawMaterial, models.PROTECT,
                                     related_name="layout_variants")
    template = models.ForeignKey(LayoutTemplate, models.PROTECT, related_name="layout_variants")

    class Meta:
        verbose_name = _("variante de disposition")
        verbose_name_plural = _("variantes de disposition")
        ordering = ["entry", "pk"]
        constraints = [models.UniqueConstraint(fields=["entry", "raw_material"],
                                               name="uniq_layout_variant")]

    def clean(self) -> None:
        if not (self.entry_id and self.raw_material_id and self.template_id):
            return
        if self.raw_material.supply_form != RawMaterial.SupplyForm.BUNDLE:
            raise ValidationError({"raw_material": _("Réservé aux fardeaux.")})
        if (self.template.product_id != self.entry.product_id
                or self.template.sheet.raw_material_id != self.raw_material_id):
            raise ValidationError({"template": _("Le gabarit ne correspond pas à l'entrée.")})

    def __str__(self) -> str:
        return f"{self.entry} / {self.raw_material}"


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
