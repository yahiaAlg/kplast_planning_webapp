"""Sign-in, company information, theme, audit journal. The dashboard lives in `cutting`,
because `core` may not depend on other modules (requirements §7.1)."""
from __future__ import annotations

from django.http import FileResponse, HttpRequest, HttpResponse, JsonResponse
from functools import reduce
from typing import Any, Callable

from django.apps import apps
from django.conf import settings
from django.contrib import messages
from django.contrib.auth import login, logout
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import IntegrityError
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render, resolve_url
from django.utils.translation import gettext as _
from django.views.decorators.cache import never_cache
from django.views.decorators.debug import sensitive_post_parameters
from django.views.decorators.http import require_GET, require_POST, require_http_methods

from core import quick, records
from core.forms import AuditFilterForm, CompanyInformationForm, LoginForm, ThemeForm
from core.http import paginate, redirect_back, require_capability, serve_upload
from core.models import AuditLog, CompanyInformation, Profile
from core.permissions import can, is_admin
from core.tables import Columns

AUDIT_COLUMNS: Columns = {
    "at": lambda o: o.at, "user": lambda o: str(o.user or ""), "action": lambda o: o.action,
    "entity": lambda o: o.entity, "entity_id": lambda o: o.entity_id}


@sensitive_post_parameters()
@never_cache
@require_http_methods(["GET", "POST"])
def login_view(request: HttpRequest) -> HttpResponse:
    """core/login.html: form, next."""
    if request.user.is_authenticated:
        return redirect(settings.LOGIN_REDIRECT_URL)
    form = LoginForm(request, data=request.POST or None)
    if request.method == "POST" and form.is_valid():
        login(request, form.get_user())
        return redirect_back(request, resolve_url(settings.LOGIN_REDIRECT_URL))
    return render(request, "core/login.html",
                  {"form": form,
                   "next": request.POST.get("next") or request.GET.get("next", "")})


@login_required
@require_POST
def logout_view(request: HttpRequest) -> HttpResponse:
    logout(request)
    return redirect("core:login")


@login_required
@require_POST
def set_theme(request: HttpRequest) -> HttpResponse:
    """Posted by the top-bar control; `next` is the page to return to."""
    profile, _created = Profile.objects.get_or_create(user=request.user)  # type: ignore[misc]  # login_required
    form = ThemeForm(request.POST, instance=profile)
    if form.is_valid():
        form.save()
    else:
        messages.error(request, _("Thème inconnu."))
    return redirect_back(request, resolve_url(settings.LOGIN_REDIRECT_URL))


def save_display_mode(user: Any, mode: str) -> bool:
    """Remembered per user; False for an unknown mode. Updates `user.profile` in place."""
    if mode not in Profile.DisplayMode.values:
        return False
    profile, _created = Profile.objects.get_or_create(user=user)
    profile.display_mode = mode
    profile.save(update_fields=["display_mode"])
    user.profile = profile
    return True


@login_required
@require_POST
def set_display_mode(request: HttpRequest) -> HttpResponse:
    """The Simplifié | Technique switch (FS §11.5)."""
    if not save_display_mode(request.user, request.POST.get("display_mode", "")):
        messages.error(request, _("Mode d'affichage inconnu."))
    return redirect_back(request, resolve_url(settings.LOGIN_REDIRECT_URL))


@login_required
@require_capability("manage_users")  # "Users and settings": Admin only
@require_http_methods(["GET", "POST"])
def company_information(request: HttpRequest) -> HttpResponse:
    """core/company_form.html: form, company."""
    company = CompanyInformation.load()
    form = CompanyInformationForm(request.POST or None, request.FILES or None, instance=company)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, _("Informations de l'entreprise enregistrées."))
        return redirect("core:company_information")
    return render(request, "core/company_form.html", {"form": form, "company": company})


@login_required
@require_GET
def company_logo(request: HttpRequest) -> FileResponse:
    return serve_upload(CompanyInformation.load().logo)


@login_required
@require_capability("view")
@require_GET
def audit_log(request: HttpRequest) -> HttpResponse:
    """core/audit_log.html: filter_form, page_obj, query (filters for page links)."""
    filter_form = AuditFilterForm(request.GET or None)
    entries = filter_form.apply(AuditLog.objects.select_related("user").order_by("-at", "-pk"))
    return render(request, "core/audit_log.html", {
        "filter_form": filter_form, **paginate(request, entries, columns=AUDIT_COLUMNS)})


# --- Quick add from a select (update 3.4) -------------------------------------

@login_required
@require_http_methods(["GET", "POST"])
def quick_add(request: HttpRequest, key: str) -> HttpResponse:
    """GET: the form of the popup. POST: saves and returns the new option as JSON, or the
    form again with its errors (status 400)."""
    spec = quick.REGISTRY.get(key)
    if spec is None or spec.form is None:
        raise Http404
    if not (can(request.user, spec.capability) and spec.allowed(request.user)):
        raise PermissionDenied
    posted = request.method == "POST"
    form = spec.form(request.POST if posted else None, request.FILES if posted else None,
                     request.user)
    form.quick = False  # no popup inside a popup
    if not posted:  # values already typed on the calling screen
        form.initial.update({k: v for k, v in request.GET.items() if k in form.fields})
    if posted and form.is_valid():
        obj = spec.save(form, request.user) if spec.save else form.save()
        if obj is not None:
            return JsonResponse({"value": spec.value(obj), "label": str(obj),
                                 "attrs": spec.attrs(obj)})
    return render(request, "core/_quick_form.html", {"form": form},
                  status=400 if posted else 200)


# --- Administrator: delete and approve any record -----------------------------

def _record(request: HttpRequest, label: str, pk: int) -> Any:
    if not is_admin(request.user):
        raise PermissionDenied
    if label not in records.RECORDS:
        raise Http404
    return get_object_or_404(apps.get_model(label), pk=pk)


def _after_delete(obj: Any, label: str) -> Callable[[], HttpResponse]:
    """The record's parent page if it still exists, else its list. Reads the links now,
    before they are gone."""
    pages = {"refdata.dimensioncode": ("refdata:version_detail", "refdata.catalogueversion", "version_id"),
             "refdata.cutreference": ("refdata:version_detail", "refdata.catalogueversion", "version_id"),
             "refdata.formatpart": ("refdata:format_detail", "refdata.canformat", "can_format_id"),
             "estimation.machineprofile": ("estimation:machine_detail", "estimation.machine", "machine_id"),
             "cutting.planrevision": ("cutting:job_detail", "cutting.cuttingjob", "job_id"),
             "cutting.approval": ("cutting:job_detail", "cutting.cuttingjob", "revision.job_id"),
             "cutting.executionrecord": ("cutting:job_detail", "cutting.cuttingjob", "revision.job_id")}
    page, parent, path = pages.get(label, (records.RECORDS[label][1], "", ""))
    pk = reduce(getattr, path.split("."), obj) if path else None

    def done() -> HttpResponse:
        if pk and apps.get_model(parent).objects.filter(pk=pk).exists():
            return redirect(page, pk)
        return redirect(records.RECORDS[label][1])

    return done


@login_required
@require_http_methods(["GET", "POST"])
def record_delete(request: HttpRequest, label: str, pk: int) -> HttpResponse:
    obj = _record(request, label, pk)
    plan = records.collect(obj)
    if request.method == "POST":
        if plan.released and not request.POST.get("confirm_released"):
            messages.error(request, _("Confirmez la suppression des plans lancés."))
        else:
            name = str(obj)
            done = _after_delete(obj, label)
            try:
                records.delete(obj)
            except (IntegrityError, ValidationError) as error:
                messages.error(request, _("Suppression impossible : %(why)s") % {"why": error})
            else:
                messages.success(request, _("Supprimé : %(name)s") % {"name": name})
                return done()
    version = obj if label == "refdata.catalogueversion" else getattr(obj, "version", None)
    return render(request, "core/confirm_delete.html", {
        "object": obj, "groups": plan.groups(), "detached": plan.detached(),
        "released": plan.released,
        "published": bool(getattr(version, "published_at", None))})


@login_required
@require_POST
def record_approve(request: HttpRequest, label: str, pk: int) -> HttpResponse:
    obj = _record(request, label, pk)
    try:
        records.approve(obj)
    except (IntegrityError, ValidationError) as error:
        messages.error(request, " ".join(getattr(error, "messages", [str(error)])))
    else:
        messages.success(request, _("Approuvé : %(name)s") % {"name": obj})
    return redirect_back(request, records.RECORDS[label][1])
