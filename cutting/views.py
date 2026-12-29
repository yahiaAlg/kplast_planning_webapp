"""Dashboard, cutting jobs and workflow transitions (requirements §11).

A successful POST redirects. A refused one shows the page again with the status of
requirements §12 (400 input, 403 role, 409 state or stale lock_version, 422 geometry).
Roles and states are enforced by cutting.services.

Templates to write later:
  cutting/job_list.html     filter_form, page_obj (job.history.0 = current revision), query,
                            can_create; job.notices (cutting.notices, current revision)
  cutting/job_form.html     form, job (None on creation), revision, title
  cutting/job_detail.html   job, revision, revisions, plan (frozen, or None), approvals,
                            executions, forms (one per action open to this user), error,
                            notices (of the shown revision). A code notice posts to job_code:
                            `lock_version` and `action` = one of notice.actions. A count
                            notice: "correct_count" posts to refdata:material_count with
                            `declared_count` and `next`; "correct_dimensions" links to job_edit
                            or job_revise; "add_entry" links to wizard_material?material= (other
                            dimensions) or, with notice.entry, entry_variant (other layout).
                            can_unblock links to job_unblock
  cutting/job_unblock.html  job, revision, difference (declared, computed, sheets,
                            sheets_declared; None if nothing to unblock), form (POST)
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
from django.urls import reverse
from django.utils.safestring import mark_safe
from django.utils.translation import gettext as _
from django.views.decorators.http import require_GET, require_POST, require_http_methods

from core.errors import ServiceError
from core.http import paginate, require_capability
from core.permissions import R, can, role_of, is_admin
from core.tables import Columns
from cutting import services
from cutting.dashboard import dashboard_data
from cutting.display import is_simple, simple_view
from cutting.drawing import dimension_legend, render_svg
from cutting.explain import explain
from cutting.notices import order_notices
from cutting.reports import code_label
from engine import psf
from cutting.forms import (ApprovalForm, ExecutionForm, JobCreateForm, JobEditForm,
                           JobFilterForm, LockForm, ReasonForm, TrialForm)
from cutting.models import CuttingJob, PlanRevision

S = CuttingJob.Status
view_access = require_capability("view")
create_access = require_capability("create_jobs")
unblock_access = require_capability("unblock_count")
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

def _first(job: CuttingJob, name: str) -> Any:
    history = getattr(job, "history")
    return getattr(history[0], name) if history else None


JOB_COLUMNS: Columns = {
    "number": lambda o: o.number, "status": lambda o: str(o.get_status_display()),
    "product": lambda o: str(_first(o, "product") or ""),
    "sheet": lambda o: str(_first(o, "sheet") or ""),
    "quantity": lambda o: _first(o, "quantity"), "requester": lambda o: str(o.requester),
    "created": lambda o: o.created_at}

@login_required
@view_access
@require_GET
def job_list(request: HttpRequest) -> HttpResponse:
    filter_form = JobFilterForm(request.GET or None)
    history = PlanRevision.objects.select_related("product", "sheet").order_by("-rev")
    jobs = filter_form.apply(CuttingJob.objects.select_related("requester").prefetch_related(
        Prefetch("revisions", queryset=history, to_attr="history")).order_by("-created_at", "-pk"))
    context = paginate(request, jobs, columns=JOB_COLUMNS)
    for job in context["page_obj"]:
        setattr(job, "notices", order_notices(cast(User, request.user), job.history[0]))
    return render(request, "cutting/job_list.html", {
        "filter_form": filter_form, "can_create": can(request.user, "create_jobs"), **context})


def _editable(user: User) -> tuple[str, ...]:
    return (*EDITABLE, S.SUBMITTED, S.CANCELLED) if is_admin(user) else EDITABLE


def _open_actions(user: User, job: CuttingJob, revision: PlanRevision) -> list[str]:
    """Actions this user may start now on the current revision."""
    names = [name for name, (statuses, capability, _form) in ACTIONS.items()
             if job.status in statuses and can(user, capability)]
    if is_admin(user) and job.status == S.CALCULATED:
        names.append("approve")
    if "trial" in names and revision.frozen["plan"]["data_status"] != "computed":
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
    if revision.snapshot and is_simple(request.user):
        drawing = {"simple": simple_view(revision.snapshot, str(revision)),
                   "code_label": code_label(revision.snapshot),
                   "designation": revision.snapshot["designation"],
                   "image_url": reverse("cutting:simple_image", args=[job.pk, revision.rev])}
    elif revision.snapshot:  # frozen data only; render_svg escapes its text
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
        # Not the current path: after a refused POST that one accepts no GET.
        "mode_next": reverse("cutting:job_detail", args=[job.pk])
        + ("" if revision == current else f"?rev={revision.rev}"),
        "notices": order_notices(cast(User, request.user), revision),
        "can_unblock": (revision == current and job.status == S.APPROVED
                        and can(request.user, "unblock_count")
                        and services.count_difference(revision) is not None),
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


@login_required
@unblock_access
@get_or_post
def job_unblock(request: HttpRequest, pk: int) -> HttpResponse:
    """The Administrator releases despite a declared-count mismatch, with a reason (BR-26).
    The page shows the sheets required at both counts."""
    job = get_object_or_404(CuttingJob, pk=pk)
    form = ReasonForm(request.POST or None, initial={"lock_version": job.lock_version})
    status = 200
    if request.method == "POST":
        status = 400
        if form.is_valid():
            try:
                services.release_unblocked(cast(User, request.user), job,
                                           form.cleaned_data["lock_version"],
                                           form.cleaned_data["reason"])
            except ServiceError as error:
                form.add_service_error(error)
                status = error.status
                job.refresh_from_db()
            else:
                messages.success(request, _("Plan lancé malgré l'écart de nombre."))
                return redirect("cutting:job_detail", pk)
    revision = job.current_revision
    difference = services.count_difference(revision) if job.status == S.APPROVED else None
    if request.method == "GET" and difference is None:
        messages.error(request, _("Aucun écart de nombre à débloquer."))
        return redirect("cutting:job_detail", pk)
    return render(request, "cutting/job_unblock.html", {
        "job": job, "revision": revision, "difference": difference, "form": form}, status=status)


CODE_ACTIONS = {"update": services.update_code, "transform": services.transform_code}


@login_required
@require_POST
def job_code(request: HttpRequest, pk: int) -> HttpResponse:
    """Answer to a former-code notice (FS §5.9). The services check role and state."""
    job = get_object_or_404(CuttingJob, pk=pk)
    user, action = cast(User, request.user), request.POST.get("action", "")
    form = LockForm(request.POST)
    try:
        if not form.is_valid() or action not in (*CODE_ACTIONS, "keep"):
            raise ServiceError("E-INPUT", _("Action inconnue."), "action", 400)
        if action == "keep":
            services.keep_code(user, job.current_revision)
        else:
            CODE_ACTIONS[action](user, job, form.cleaned_data["lock_version"])
    except ServiceError as error:
        job.refresh_from_db()
        return _detail(request, job, error=str(error.message), status=error.status)
    messages.success(request, _("Ancien code conservé.") if action == "keep"
                     else _("Code mis à jour."))
    return redirect("cutting:job_detail", pk)


# --- Saved plans and reports --------------------------------------------------

PLAN_COLUMNS: Columns = {
    "plan": lambda o: f"{o.job.number} rév. {o.rev}", "product": lambda o: str(o.product),
    "sheet": lambda o: str(o.sheet), "psf": lambda o: o.psf_code,
    "strategy": lambda o: str(o.get_strategy_display())}


def _saved_plans(request: HttpRequest, template: str) -> HttpResponse:
    """Every calculated revision; the filter applies to its job."""
    filter_form = JobFilterForm(request.GET or None)
    revisions = PlanRevision.objects.filter(
        snapshot__isnull=False, job__in=filter_form.apply(CuttingJob.objects.all())
    ).select_related("job", "product", "sheet").order_by("-job__created_at", "-job_id", "-rev")
    return render(request, template, {"filter_form": filter_form,
                                      **paginate(request, revisions, columns=PLAN_COLUMNS)})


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
