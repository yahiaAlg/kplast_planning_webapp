from __future__ import annotations

from django.db import models
from django.db.models import Q
from django.utils.translation import gettext_lazy as _

from core.models import ReferenceModel, TimeStampedModel, optional_length
from refdata.models import CanFormat, CuttingProduct


class Material(models.TextChoices):
    TINPLATE = "tinplate", _("Fer blanc")
    ECCS = "eccs", _("Fer chromé")
    VARNISH_INTERNAL = "varnish_internal", _("Vernis intérieur / blanc")
    WHITE_EXTERNAL = "white_external", _("Blanc extérieur")
    VARNISH_OVERPRINT = "varnish_overprint", _("Vernis de surimpression / or")
    COMPOUND = "compound", _("Joint compound")
    VARNISH_REPAIR = "varnish_repair", _("Vernis de retouche")
    TAB_STRIP = "tab_strip", _("Bande languette")
    COPPER_WIRE = "copper_wire", _("Fil de cuivre")
    SEAM_POWDER = "seam_powder", _("Poudre de soudure")
    SEAM_VARNISH = "seam_varnish", _("Vernis de soudure")
    THINNER = "thinner", _("Diluant")
    NITROGEN = "nitrogen", _("Azote liquide")
    PALLET = "pallet", _("Palette bois")
    FRAME = "frame", _("Cadre")
    LAYER_PAD = "layer_pad", _("Intercalaire carton")
    STRETCH_FILM = "stretch_film", _("Film étirable")
    STRAPPING = "strapping", _("Feuillard plastique")
    COVER_EOE = "cover_eoe", _("Couvercle EOE acheté")
    COVER_END = "cover_end", _("Fond END acheté")


class PartKind(models.TextChoices):
    BODY = "body", _("Corps")
    END = "end", _("END")
    EOE = "eoe", _("EOE")
    DRD = "drd", _("DRD")


class ConsumptionRate(ReferenceModel):
    class Basis(models.TextChoices):
        G_M2 = "g_m2", _("g/m²")
        G_COVER = "g_cover", _("g par couvercle")
        G_CAN = "g_can", _("g par boîte")
        L_CAN = "l_can", _("L par boîte")
        L_KG = "l_kg", _("L par kg")
        PER_MILLION = "per_million", _("par million de boîtes")

    material = models.CharField(_("matière"), max_length=20, choices=Material)
    basis = models.CharField(_("base"), max_length=12, choices=Basis)
    can_format = models.ForeignKey(CanFormat, models.PROTECT, null=True, blank=True,
                                   related_name="rates")
    diameter = optional_length(_("diamètre"))
    part_kind = models.CharField(_("pièce"), max_length=4, choices=PartKind, blank=True)
    value = models.DecimalField(_("valeur"), max_digits=16, decimal_places=6)
    source = models.CharField(_("source"), max_length=200)
    effective_from = models.DateField(_("applicable à partir du"))

    class Meta:
        ordering = ["material", "-effective_from"]
        constraints = [
            models.UniqueConstraint(
                fields=["material", "basis", "can_format", "diameter", "part_kind",
                        "effective_from", "version"],
                name="uniq_rate", nulls_distinct=False),
            models.CheckConstraint(condition=Q(value__gte=0), name="rate_gte_0"),
        ]

    def __str__(self) -> str:
        return f"{self.get_material_display()} {self.value} {self.get_basis_display()}"


class UnitPrice(ReferenceModel):
    class Unit(models.TextChoices):
        TONNE = "t", _("t")
        KG = "kg", _("kg")
        LITRE = "l", _("L")
        PIECE = "pc", _("pièce")
        METRE = "m", _("m")
        ROLL = "roll", _("rouleau")

    material = models.CharField(_("matière"), max_length=20, choices=Material)
    diameter = optional_length(_("diamètre (couvercles)"))
    unit = models.CharField(_("unité"), max_length=4, choices=Unit)
    amount = models.DecimalField(_("montant"), max_digits=16, decimal_places=2)
    currency = models.CharField(_("devise"), max_length=3, default="DZD")
    source = models.CharField(_("source"), max_length=200)
    effective_from = models.DateField(_("applicable à partir du"))

    class Meta:
        ordering = ["material", "-effective_from"]
        constraints = [
            models.UniqueConstraint(fields=["material", "diameter", "effective_from", "version"],
                                    name="uniq_price", nulls_distinct=False),
            models.CheckConstraint(condition=Q(amount__gte=0), name="price_gte_0"),
        ]

    def __str__(self) -> str:
        return f"{self.get_material_display()} {self.amount} {self.currency}/{self.unit}"


class Machine(ReferenceModel):
    class Kind(models.TextChoices):
        SHEAR = "shear", _("Mise en feuilles")
        COATER = "coater", _("Vernissage / impression")
        SLITTER = "slitter", _("Refente des flans")
        LINE = "line", _("Ligne d'assemblage")
        OTHER = "other", _("Autre")

    # limits: {"width"|"length"|"thickness"|"blank_height"|"strips": [min, max]};
    # a line lists its can format names under "formats".
    kind = models.CharField(_("type"), max_length=7, choices=Kind, default=Kind.OTHER)
    name = models.CharField(_("nom"), max_length=100, unique=True)
    operation = models.CharField(_("opération"), max_length=150)
    limits = models.JSONField(_("limites"), default=dict, blank=True)

    def __str__(self) -> str:
        return self.name


class MachineProfile(ReferenceModel):
    class Origin(models.TextChoices):
        CATALOGUE = "catalogue", _("Catalogue")
        MEASURED = "measured", _("Mesuré")

    machine = models.ForeignKey(Machine, models.PROTECT, related_name="profiles")
    name = models.CharField(_("nom"), max_length=100)
    # Keys: cuts_per_min, m_per_min (shear); sheets_per_min, strokes_per_min (slitter);
    # cans_per_min (line).
    speeds = models.JSONField(_("vitesses"), default=dict, blank=True)
    unit = models.CharField(_("unité"), max_length=30, blank=True)
    source = models.CharField(_("source"), max_length=200)
    origin = models.CharField(_("origine"), max_length=9, choices=Origin)
    is_default = models.BooleanField(_("par défaut"), default=False)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["machine", "name", "version"], name="uniq_profile"),
            models.UniqueConstraint(fields=["machine"], condition=Q(is_default=True),
                                    name="one_default_profile"),
        ]

    def __str__(self) -> str:
        return f"{self.machine} — {self.name}"


class Estimate(TimeStampedModel):
    name = models.CharField(_("intitulé"), max_length=150)
    period_start = models.DateField(_("début"))
    period_end = models.DateField(_("fin"))
    demand = models.JSONField(_("demande"), default=dict)
    # Line calendar from the budget (FS §16, register V-30).
    shifts = models.PositiveSmallIntegerField(_("postes"), default=2)
    hours_per_shift = models.DecimalField(_("heures par poste"), max_digits=4, decimal_places=2,
                                          default=7)
    days_per_month = models.PositiveSmallIntegerField(_("jours par mois"), default=22)
    efficiency = models.DecimalField(_("rendement"), max_digits=4, decimal_places=3,
                                     default="0.800")
    versions_used = models.JSONField(_("versions utilisées"), default=dict, blank=True)
    resources = models.JSONField(_("heures et charges"), default=list, blank=True)
    warnings = models.JSONField(_("avertissements"), default=list, blank=True)
    is_partial = models.BooleanField(_("partiel"), default=False)

    class Meta:
        ordering = ["-created_at"]
        constraints = [models.CheckConstraint(
            condition=Q(period_end__gte=models.F("period_start")), name="estimate_period_order")]

    def __str__(self) -> str:
        return self.name


class EstimateLine(TimeStampedModel):
    estimate = models.ForeignKey(Estimate, models.CASCADE, related_name="lines")
    month = models.DateField(_("mois"))
    can_format = models.ForeignKey(CanFormat, models.PROTECT, related_name="+")
    part = models.CharField(_("pièce"), max_length=6, choices=CuttingProduct.Role, blank=True)
    material = models.CharField(_("matière"), max_length=20, choices=Material)
    quantity = models.DecimalField(_("quantité"), max_digits=18, decimal_places=6)
    unit = models.CharField(_("unité"), max_length=10)
    # Part of a sheet line's quantity: the coil side margins (FS §6.6); empty without them.
    margin_scrap = models.DecimalField(_("dont chute de marges"), max_digits=18,
                                       decimal_places=6, null=True, blank=True)
    sheets = models.PositiveBigIntegerField(_("feuilles"), null=True, blank=True)
    price = models.DecimalField(_("prix"), max_digits=16, decimal_places=2, null=True, blank=True)
    cost = models.DecimalField(_("coût"), max_digits=16, decimal_places=2, null=True, blank=True)
    rate = models.ForeignKey(ConsumptionRate, models.PROTECT, null=True, blank=True,
                             related_name="lines")
    unit_price = models.ForeignKey(UnitPrice, models.PROTECT, null=True, blank=True,
                                   related_name="lines")

    class Meta:
        ordering = ["month", "can_format", "part", "material"]

    def __str__(self) -> str:
        return f"{self.month:%Y-%m} {self.can_format} {self.get_material_display()}"
