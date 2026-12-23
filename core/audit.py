"""Audit helpers. QuerySet.update() and bulk_create() send no signals:
code that uses them must call log_action() itself (as must every export)."""
from __future__ import annotations

from typing import Any, Collection
from django.db.models import Model
from django.contrib.auth.models import AnonymousUser, User
import json
from decimal import Decimal

from django.core.serializers.json import DjangoJSONEncoder
from django.db import models

from core.context import current_user
from core.models import AuditLog

SKIPPED = {"created_at", "updated_at", "password", "last_login", "snapshot"}


def serialize(instance: models.Model, only: Collection[str] | None = None) -> dict[str, Any]:
    """JSON-safe field values, normalised so that 935 equals 935.000."""
    data = {}
    for field in instance._meta.concrete_fields:
        if field.name in SKIPPED:
            continue
        if only is not None and field.name not in only and field.attname not in only:
            continue
        value = field.value_from_object(instance)
        if isinstance(field, models.FileField):
            value = str(value or "")
        elif value is not None and not isinstance(field, models.JSONField):
            value = field.to_python(value)
            if isinstance(field, models.DecimalField):
                value = value.quantize(Decimal(1).scaleb(-field.decimal_places))
        data[field.attname] = value
    return json.loads(json.dumps(data, cls=DjangoJSONEncoder))


def log_action(action: str, instance: Model, *, before: dict[str, Any] | None = None, after: dict[str, Any] | None = None, user: User | None = None) -> AuditLog:
    return AuditLog.objects.create(
        user=user or current_user(), action=action, entity=instance._meta.label,
        entity_id=str(instance.pk or ""), before=before, after=after)
