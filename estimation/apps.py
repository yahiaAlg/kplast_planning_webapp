from __future__ import annotations

from django.apps import AppConfig


class EstimationConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "estimation"

    def ready(self) -> None:
        from . import quick, signals  # noqa: F401
        quick.register_all()
