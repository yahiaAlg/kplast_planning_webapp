from __future__ import annotations

from django.apps import AppConfig


class CuttingConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "cutting"

    def ready(self) -> None:
        from django.utils.translation import gettext_lazy as _

        from core.phases import PHASES, Phase

        PHASES.register(Phase(code="D", number=1, name=_("Découpe"), app="cutting", menu=(
            (_("Travaux"), "cutting:job_list"), (_("Nouveau travail"), "cutting:job_create"),
            (_("Plans enregistrés"), "cutting:plan_list"))))
        from . import signals  # noqa: F401
