"""Outputs of a revision, built from its snapshot only and audit-logged (requirements §12).
There is no PDF library: the print pages are saved as PDF from the browser.

Templates to write later (standalone, @media print, A4/A3 landscape; all get `company`):
  cutting/plan_print.html        svg, tb, figures, areas, warnings, revision, approvals,
                                 executions
  cutting/summary_print.html     tb, rows, areas, warnings, revision
  cutting/comparison_print.html  tb, comparison, revision
  cutting/trail_print.html       tb, steps, snapshot, revision
"""
from __future__ import annotations

from typing import Any, Callable, cast
from django.http import HttpRequest, HttpResponse
from django.http.response import HttpResponseBase
from cutting.models import CuttingJob, PlanRevision
_Builder = Callable[[HttpRequest, PlanRevision], HttpResponse]
View = Callable[..., HttpResponseBase]
import json

from django.contrib.auth.decorators import login_required
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, render
from django.utils.safestring import mark_safe
from django.utils.translation import gettext as _
from django.views.decorators.http import require_GET

from core.exports import csv_response, log_export
from core.http import require_capability
from core.models import CompanyInformation
from cutting import reports
from cutting.display import is_simple, simple_view
from cutting.drawing import render_simple, render_svg
from cutting.models import CuttingJob, PlanRevision


def output(kind: str) -> Callable[[_Builder], View]:
    """GET for every role; the view receives the calculated revision."""
    def decorator(build: _Builder) -> View:
        @login_required
        @require_capability("view")
        @require_GET
        def view(request: HttpRequest, pk: int, rev: int) -> HttpResponse:
            revision = get_object_or_404(
                PlanRevision.objects.select_related("job__requester", "submitted_by"),
                job_id=pk, rev=rev, snapshot__isnull=False)
            response = build(request, revision)
            log_export(request, kind, revision)
            return response

        return view

    return decorator


def _filename(revision: PlanRevision, suffix: str) -> str:
    return f"{revision.job.number}-r{revision.rev}{suffix}"


def _print(request: HttpRequest, revision: PlanRevision, template: str, simple: bool = False,
           **context: Any) -> HttpResponse:
    """`simple` pages show the Simplifié view; every page names its mode (FS §11.5)."""
    if simple:
        context["simple"] = simple_view(cast("dict[str, Any]", revision.snapshot), str(revision),
                                        grey=True)
    return render(request, f"cutting/{template}.html",
                  {"revision": revision, "tb": reports.title_block(revision),
                   "mode_name": _("Simplifié") if simple else _("Technique"),
                   "company": CompanyInformation.load(), **context})


def _svg(revision: PlanRevision, grey: bool = False) -> str:
    return render_svg(revision.frozen["plan"], str(revision), grey)


@output("svg")
def plan_svg(request: HttpRequest, revision: PlanRevision) -> HttpResponse:
    response = HttpResponse(_svg(revision), content_type="image/svg+xml")
    response["Content-Disposition"] = f'attachment; filename="{_filename(revision, ".svg")}"'
    return response


@output("image")
def simple_image(request: HttpRequest, revision: PlanRevision) -> HttpResponse:
    """The simplified drawing as a file (FS §11.5)."""
    response = HttpResponse(render_simple(cast("dict[str, Any]", revision.snapshot), str(revision)),
                            content_type="image/svg+xml")
    response["Content-Disposition"] = (
        f'attachment; filename="{_filename(revision, "-simplifie.svg")}"')
    return response


@output("plan_print")
def plan_print(request: HttpRequest, revision: PlanRevision) -> HttpResponse:
    return _print(request, revision, "plan_print", is_simple(request.user),
                  svg=mark_safe(_svg(revision, grey=True)),  # text is escaped by render_svg
                  figures=revision.frozen["plan"]["result"],
                  areas=reports.area_rows(revision.frozen),
                  warnings=reports.warning_texts(revision.frozen),
                  unblock=getattr(revision, "count_unblock", None),
                  approvals=revision.approvals.select_related("user"),
                  executions=revision.executions.select_related("operator"))


@output("summary_print")
def summary_print(request: HttpRequest, revision: PlanRevision) -> HttpResponse:
    inputs = cast("dict[str, Any]", revision.snapshot)["inputs"]
    units = dict(CuttingJob._meta.get_field("unit").flatchoices)
    return _print(request, revision, "summary_print", is_simple(request.user),
                  rows=reports.summary_rows(revision),
                  areas=reports.area_rows(revision.frozen),
                  warnings=reports.warning_texts(revision.frozen),
                  quantity=inputs["quantity"], unit=units.get(inputs["unit"], inputs["unit"]),
                  coil=reports.coil_figures(revision.snapshot),
                  unblock=getattr(revision, "count_unblock", None))


@output("summary_csv")
def summary_csv(request: HttpRequest, revision: PlanRevision) -> HttpResponse:
    return csv_response(_filename(revision, "-synthese.csv"), [_("Rubrique"), _("Valeur")],
                        reports.summary_rows(revision))


@output("comparison_print")
def comparison_print(request: HttpRequest, revision: PlanRevision) -> HttpResponse:
    comparison = revision.frozen.get("comparison")
    if comparison is None:  # calculated before comparisons were frozen
        raise Http404
    return _print(request, revision, "comparison_print", comparison=comparison)


@output("trail_print")
def trail_print(request: HttpRequest, revision: PlanRevision) -> HttpResponse:
    return _print(request, revision, "trail_print", steps=reports.trail(revision),
                  snapshot=revision.snapshot)


@output("trail_json")
def trail_json(request: HttpRequest, revision: PlanRevision) -> HttpResponse:
    data = {"trail": reports.trail(revision), "snapshot": revision.snapshot,
            "sha256": revision.snapshot_sha256}
    response = HttpResponse(json.dumps(data, sort_keys=True, ensure_ascii=False, indent=2),
                            content_type="application/json")
    response["Content-Disposition"] = f'attachment; filename="{_filename(revision, "-trail.json")}"'
    return response
