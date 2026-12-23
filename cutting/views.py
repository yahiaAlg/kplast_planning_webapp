"""Dashboard, cutting jobs and workflow transitions (requirements §11).

A successful POST redirects. A refused one shows the page again with the status of
requirements §12 (400 input, 403 role, 409 state or stale lock_version, 422 geometry).
Roles and states are enforced by cutting.services.

Templates to write later:
  cutting/job_list.html     filter_form, page_obj (job.history.0 = current revision), query,
                            can_create
  cutting/job_form.html     form, job (None on creation), revision, title
  cutting/job_detail.html   job, revision, revisions, plan (frozen, or None), approvals,
                            executions, forms (one per action open to this user), error
  cutting/plan_list.html, cutting/report_list.html   filter_form, page_obj, query
"""
from __future__ import annotations

from typing import Any, Callable, Collection
from cutting.forms import LockForm
from cutting.forms import _JobInputsForm
from django.http import HttpRequest, HttpResponse
from django.contrib.auth.models import User
from cutting.models import CuttingJob, PlanRevision
from typing import TYPE_CHECKING, cast
if TYPE_CHECKING:
    from django_stubs_ext import StrOrPromise
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db.models import Prefetch
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.safestring import mark_safe
from django.utils.translation import gettext as _
from django.views.decorators.http import require_GET, require_POST, require_http_methods

from core.errors import ServiceError
from core.http import paginate, require_capability
from core.permissions import R, can, role_of, is_admin
from cutting import services
from cutting.dashboard import dashboard_data
from cutting.drawing import dimension_legend, render_svg
from cutting.explain import explain
from engine import psf
from cutting.forms import (ApprovalForm, ExecutionForm, JobCreateForm, JobEditForm,
                           JobFilterForm, LockForm, ReasonForm, TrialForm)
from cutting.models import CuttingJob, PlanRevision

S = CuttingJob.Status
view_access = require_capability("view")
create_access = require_capability("create_jobs")
get_or_post = require_http_methods(["GET", "POST"])

EDITABLE = (S.DRAFT, S.CALCULATED)
REVISABLE = (S.APPROVED, S.RELEASED, S.EXECUTED)
# action: (statuses it starts from, capability, form)
ACTIONS = {
    "calculate": (EDITABLE, "create_jobs", LockForm),
    "trial": ((S.CALCULATED,), "approve_trial", TrialForm),
    "submit": ((S.CALCULATED,), "submit_jobs", LockForm),
    "approve": ((S.SUBMITTED,), "approve_jobs", ApprovalForm),
    "reject": ((S.SUBMITTED,), "approve_jobs", ReasonForm),
    "release": ((S.APPROVED,), "approve_jobs", LockForm),
    "execute": ((S.RELEASED,), "record_execution", ExecutionForm),
    "cancel": ((S.DRAFT,), "view", ReasonForm),  # creator or Admin, checked below
}


@login_required
@view_access
@require_GET
def dashboard(request: HttpRequest) -> HttpResponse:
    """cutting/dashboard.html: see cutting.dashboard.dashboard_data()."""
    return render(request, "cutting/dashboard.html", dashboard_data())


# --- Pages --------------------------------------------------------------------

@login_required
@view_access
@require_GET
def job_list(request: HttpRequest) -> HttpResponse:
    filter_form = JobFilterForm(request.GET or None)
    history = PlanRevision.objects.select_related("product", "sheet").order_by("-rev")
    jobs = filter_form.apply(CuttingJob.objects.select_related("requester").prefetch_related(
        Prefetch("revisions", queryset=history, to_attr="history")).order_by("-created_at", "-pk"))
    return render(request, "cutting/job_list.html", {
        "filter_form": filter_form, "can_create": can(request.user, "create_jobs"),
        **paginate(request, jobs)})


def _editable(user: User) -> tuple[str, ...]:
    return (*EDITABLE, S.SUBMITTED, S.CANCELLED) if is_admin(user) else EDITABLE


def _open_actions(user: User, job: CuttingJob, revision: PlanRevision) -> list[str]:
    """Actions this user may start now on the current revision."""
    names = [name for name, (statuses, capability, _form) in ACTIONS.items()
             if job.status in statuses and can(user, capability)]
    if is_admin(user) and job.status == S.CALCULATED:
        names.append("approve")
    if "trial" in names and revision.snapshot["plan"]["data_status"] != "computed":
        names.remove("trial")
    if "cancel" in names and (
            (job.requester_id != user.pk and role_of(user) != R.ADMIN)
            or job.revisions.filter(released_at__isnull=False).exists()):
        names.remove("cancel")
    return names


def _detail(request: HttpRequest, job: CuttingJob, *, bound: tuple[str, LockForm] | None = None, error: str = "", status: int = 200) -> HttpResponse:
    """`?rev=n` reads an earlier revision, without actions."""
    revisions = list(job.revisions.select_related("product", "sheet", "template"))
    current = revisions[0]
    wanted = request.GET.get("rev")
    revision = next((r for r in revisions if str(r.rev) == wanted), current)
    forms = {}
    if revision == current:
        for name in _open_actions(cast(User, request.user), job, current):
            forms[name] = ACTIONS[name][2](initial={"lock_version": job.lock_version},
                                           auto_id=f"{name}_%s")
        if bound and bound[0] in forms:
            forms[bound[0]] = bound[1]
    drawing: dict[str, Any] = {}
    if revision.snapshot:  # frozen data only; render_svg escapes its text
        drawing = {"svg": mark_safe(render_svg(revision.snapshot["plan"], str(revision), False)),
                   "explain": explain(revision.snapshot),
                   "legend": dimension_legend(revision.snapshot["plan"])}
    return render(request, "cutting/job_detail.html", {
        **drawing, "execution": psf.EXECUTIONS[psf.EXECUTION_BY_STRATEGY[revision.strategy]],
        "job": job, "revision": revision, "revisions": revisions,
        "plan": revision.snapshot["plan"] if revision.snapshot else None,
        "approvals": revision.approvals.select_related("user"),
        "executions": revision.executions.select_related("operator"),
        "forms": forms, "error": error,
        "can_edit": job.status in _editable(cast(User, request.user)) and can(request.user, "create_jobs"),
        "can_revise": job.status in REVISABLE and can(request.user, "create_jobs")},
        status=status)


@login_required
@view_access
@require_GET
def job_detail(request: HttpRequest, pk: int) -> HttpResponse:
    return _detail(request, get_object_or_404(CuttingJob, pk=pk))


def _job_form(request: HttpRequest, form: _JobInputsForm, save: Callable[[], CuttingJob], title: StrOrPromise, job: CuttingJob | None = None, revision: PlanRevision | None = None) -> HttpResponse:
    status = 200
    if request.method == "POST" and form.is_valid():
        try:
            saved = save()
        except ServiceError as error:
            form.add_service_error(error)
            status = error.status
        else:
            messages.success(request, _("Enregistré."))
            return redirect("cutting:job_detail", saved.pk)
    return render(request, "cutting/job_form.html",
                  {"form": form, "job": job, "revision": revision, "title": title},
                  status=status)


@login_required
@create_access
@get_or_post
def job_create(request: HttpRequest) -> HttpResponse:
    form = JobCreateForm(request.POST or None)
    return _job_form(request, form,
                     lambda: services.create_job(cast(User, request.user), **form.inputs()),
                     _("Nouveau travail"))


def _change(request: HttpRequest, pk: int, allowed: Collection[str], service: Callable[..., CuttingJob], title: StrOrPromise) -> HttpResponse:
    job = get_object_or_404(CuttingJob, pk=pk)
    if request.method == "GET" and job.status not in allowed:
        messages.error(request, _("Action impossible dans l'état actuel."))
        return redirect("cutting:job_detail", pk)
    revision = job.current_revision
    form = JobEditForm(request.POST or None, revision=revision)
    return _job_form(
        request, form,
        lambda: service(cast(User, request.user), job, form.cleaned_data["lock_version"], **form.changes()),
        title, job, revision)


@login_required
@create_access
@get_or_post
def job_edit(request: HttpRequest, pk: int) -> HttpResponse:
    return _change(request, pk, _editable(cast(User, request.user)), services.update_inputs, _("Modifier le travail"))


@login_required
@create_access
@get_or_post
def job_revise(request: HttpRequest, pk: int) -> HttpResponse:
    return _change(request, pk, REVISABLE, services.revise, _("Nouvelle révision"))


# --- Transitions (POST) -------------------------------------------------------

def _transition(request: HttpRequest, pk: int, action: str, run: Callable[[CuttingJob, int, Any], object], done: StrOrPromise) -> HttpResponse:
    """`run(job, lock_version, form)` calls the service."""
    job = get_object_or_404(CuttingJob, pk=pk)
    form = ACTIONS[action][2](request.POST, auto_id=f"{action}_%s")
    if not form.is_valid():
        return _detail(request, job, bound=(action, form), status=400,
                       error=form.error_payload()["error"]["message"])
    try:
        run(job, form.cleaned_data["lock_version"], form)
    except ServiceError as error:
        form.add_service_error(error)
        job.refresh_from_db()
        return _detail(request, job, bound=(action, form), status=error.status,
                       error=str(error.message))
    messages.success(request, done)
    return redirect("cutting:job_detail", pk)


@login_required
@require_POST
def job_calculate(request: HttpRequest, pk: int) -> HttpResponse:
    return _transition(request, pk, "calculate", lambda job, lock, form:
                       services.calculate_job(cast(User, request.user), job, lock), _("Calcul effectué."))


@login_required
@require_POST
def job_trial(request: HttpRequest, pk: int) -> HttpResponse:
    return _transition(request, pk, "trial", lambda job, lock, form: services.decide_trial(
        cast(User, request.user), job, lock, approve=form.approve, reason=form.cleaned_data["reason"]),
        _("Décision d'essai enregistrée."))


@login_required
@require_POST
def job_submit(request: HttpRequest, pk: int) -> HttpResponse:
    return _transition(request, pk, "submit", lambda job, lock, form:
                       services.submit(cast(User, request.user), job, lock), _("Travail soumis."))


@login_required
@require_POST
def job_approve(request: HttpRequest, pk: int) -> HttpResponse:
    return _transition(request, pk, "approve", lambda job, lock, form: services.approve(
        cast(User, request.user), job, lock, form.cleaned_data["reason"]), _("Plan approuvé."))


@login_required
@require_POST
def job_reject(request: HttpRequest, pk: int) -> HttpResponse:
    return _transition(request, pk, "reject", lambda job, lock, form: services.reject(
        cast(User, request.user), job, lock, form.cleaned_data["reason"]), _("Plan rejeté."))


@login_required
@require_POST
def job_release(request: HttpRequest, pk: int) -> HttpResponse:
    return _transition(request, pk, "release", lambda job, lock, form:
                       services.release(cast(User, request.user), job, lock), _("Plan lancé."))


@login_required
@require_POST
def job_execute(request: HttpRequest, pk: int) -> HttpResponse:
    return _transition(request, pk, "execute", lambda job, lock, form: services.record_execution(
        cast(User, request.user), job, lock, **form.record()), _("Exécution enregistrée."))


@login_required
@require_POST
def job_cancel(request: HttpRequest, pk: int) -> HttpResponse:
    return _transition(request, pk, "cancel", lambda job, lock, form: services.cancel(
        cast(User, request.user), job, lock, form.cleaned_data["reason"]), _("Travail annulé."))


# --- Saved plans and reports --------------------------------------------------

def _saved_plans(request: HttpRequest, template: str) -> HttpResponse:
    """Every calculated revision; the filter applies to its job."""
    filter_form = JobFilterForm(request.GET or None)
    revisions = PlanRevision.objects.filter(
        snapshot__isnull=False, job__in=filter_form.apply(CuttingJob.objects.all())
    ).select_related("job", "product", "sheet").order_by("-job__created_at", "-job_id", "-rev")
    return render(request, template, {"filter_form": filter_form,
                                      **paginate(request, revisions)})


@login_required
@view_access
@require_GET
def plan_list(request: HttpRequest) -> HttpResponse:
    return _saved_plans(request, "cutting/plan_list.html")


@login_required
@view_access
@require_GET
def report_list(request: HttpRequest) -> HttpResponse:
    return _saved_plans(request, "cutting/report_list.html")
