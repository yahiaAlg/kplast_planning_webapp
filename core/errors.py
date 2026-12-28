from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from django_stubs_ext import StrOrPromise
from engine.types import EngineError
from django.utils.translation import gettext_lazy as _

# The engine is Django-free and speaks English; PSF messages (E-CODE*) are already French.
ENGINE_MESSAGES = {
    "E-AREA": _("Le bilan des surfaces ne ferme pas."),
    "E-GEOM-OUT": _("Aucun flan ne tient, ou un flan sort de la surface utile de la feuille."),
    "E-GEOM-OVERLAP": _("Des flans sont plus proches que la distance permise."),
    "E-GRAIN": _("La longueur BBL n'est pas parallèle au sens de laminage."),
    "E-COUNT": _("Le nombre de pièces diffère de celui du plan."),
    "E-STRATEGY": _("Cette stratégie ne s'applique pas à ce produit et cette feuille."),
    "E-INPUT": _("Valeur manquante ou invalide."),
}
FIELD_MESSAGES = {
    "quantity": _("La quantité doit être supérieure à zéro."),
    "reject_allowance": _("Le taux de rebut ne peut pas être négatif."),
}


def engine_message(code: str, field: str, fallback: str) -> str:
    return str(FIELD_MESSAGES.get(field) if code == "E-INPUT" and field in FIELD_MESSAGES
               else ENGINE_MESSAGES.get(code, fallback))


class ServiceError(Exception):
    """Business error; `status` follows requirements §12 (400, 403, 409, 422)."""

    def __init__(self, code: str, message: StrOrPromise, field: str = "", status: int = 409) -> None:
        super().__init__(str(message))
        self.code, self.message, self.field, self.status = code, message, field, status
        self.entry: int | None = None  # id of the PSF entry an E-MATCH proposes

    @classmethod
    def from_engine(cls, error: EngineError) -> ServiceError:
        status = 400 if error.code == "E-INPUT" else 422
        message = engine_message(error.code, error.field, error.message)
        return cls(error.code, message, error.field, status)

    def as_dict(self) -> dict[str, dict[str, str]]:
        return {"error": {"code": self.code, "message": str(self.message), "field": self.field}}
