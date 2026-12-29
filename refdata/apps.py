from __future__ import annotations

from django.apps import AppConfig


class RefdataConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "refdata"

    def ready(self) -> None:
        from . import quick, signals  # noqa: F401
        quick.register_all()
