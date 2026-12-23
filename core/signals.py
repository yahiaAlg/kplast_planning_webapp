from __future__ import annotations

from typing import Any
from django.db.models import Model
from django.contrib.auth import get_user_model
from django.db.models import Max
from django.db.models.signals import post_delete, post_save, pre_save
from django.dispatch import receiver

from core.audit import log_action, serialize
from core.context import current_user
from core.models import CompanyInformation, Profile, ReferenceModel, TimeStampedModel

User = get_user_model()
_version_scopes: dict[type[Model], tuple[str, ...]] = {}


def _stored(sender: type[Model], instance: Any) -> Any:
    return sender._base_manager.filter(pk=instance.pk).first() if instance.pk else None


@receiver(pre_save, dispatch_uid="set_author")
def set_author(sender: type[Model], instance: Any, raw: bool, **kwargs: Any) -> None:
    if (isinstance(instance, TimeStampedModel) and not raw
            and instance._state.adding and not instance.created_by_id):
        instance.created_by = current_user()


# --- Audit trail (FR-03, BR-10) ---------------------------------------------
def _remember(sender: type[Model], instance: Any, raw: bool, **kwargs: Any) -> None:
    if not raw:
        instance._audit_old = _stored(sender, instance)


def _record_save(sender: type[Model], instance: Any, raw: bool, update_fields: frozenset[str] | None, **kwargs: Any) -> None:
    if raw:
        return
    old = instance.__dict__.pop("_audit_old", None)
    if old is None:
        log_action("create", instance, after=serialize(instance))
        return
    before = serialize(old)
    if update_fields is None:
        after = serialize(instance)
    else:
        fields = set(update_fields)
        if getattr(instance, "_version_bumped", False):
            fields.add("version")
        after = {**before, **serialize(instance, only=fields)}
    changed = [key for key in after if before.get(key) != after[key]]
    if changed:
        log_action("status_change" if "status" in changed else "update", instance,
                   before={k: before.get(k) for k in changed},
                   after={k: after[k] for k in changed})


def _record_delete(sender: type[Model], instance: Any, **kwargs: Any) -> None:
    log_action("delete", instance, before=serialize(instance))


def register_audit(*model_classes: type[Model]) -> None:
    for model in model_classes:
        uid = f"audit:{model._meta.label}"
        pre_save.connect(_remember, sender=model, dispatch_uid=uid)
        post_save.connect(_record_save, sender=model, dispatch_uid=uid)
        post_delete.connect(_record_delete, sender=model, dispatch_uid=uid)


# --- Reference versioning ----------------------------------------------------
def _bump_version(sender: type[Model], instance: Any, raw: bool, update_fields: frozenset[str] | None, **kwargs: Any) -> None:
    """A data change on an ACTIVE record gives it a new version number."""
    instance._version_bumped = False
    old = None if raw else _stored(sender, instance)
    if old is None or old.status != ReferenceModel.Status.ACTIVE:
        return
    new, previous = serialize(instance, only=update_fields), serialize(old)
    ignored = {"status", "version", "created_by_id"}
    if all(new[k] == previous[k] for k in new if k not in ignored):
        return
    latest = old.version
    scope = _version_scopes[sender]
    if scope:  # several rows share a natural key: stay unique within it
        siblings = sender._base_manager.filter(**{f: getattr(instance, f) for f in scope})
        latest = max(latest, siblings.aggregate(v=Max("version"))["v"] or 0)
    instance.version = latest + 1
    instance._version_bumped = True


def _persist_version(sender: type[Model], instance: Any, update_fields: frozenset[str] | None, **kwargs: Any) -> None:
    if instance._version_bumped and update_fields is not None and "version" not in update_fields:
        sender._base_manager.filter(pk=instance.pk).update(version=instance.version)


def register_versioning(model: type[Model], *scope: str) -> None:
    _version_scopes[model] = scope
    uid = f"version:{model._meta.label}"
    pre_save.connect(_bump_version, sender=model, dispatch_uid=uid)
    post_save.connect(_persist_version, sender=model, dispatch_uid=uid)


# --- Users -------------------------------------------------------------------
@receiver(post_save, sender=User, dispatch_uid="ensure_profile")
def ensure_profile(sender: type[Model], instance: Any, raw: bool, **kwargs: Any) -> None:
    if not raw:
        role = Profile.Role.ADMIN if instance.is_superuser else Profile.Role.VIEWER
        Profile.objects.get_or_create(user=instance, defaults={"role": role})


@receiver(post_save, sender=User, dispatch_uid="audit_password")
def record_password_change(sender: type[Model], instance: Any, created: bool, raw: bool, **kwargs: Any) -> None:
    # _password is set only by an explicit set_password(), not by a hash upgrade.
    if not (raw or created) and instance._password is not None:
        log_action("password_change", instance)


register_audit(User, Profile, CompanyInformation)
