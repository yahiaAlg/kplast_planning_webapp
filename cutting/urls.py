from django.urls import path

from cutting import views, views_outputs

app_name = "cutting"
urlpatterns = [
    path("", views.dashboard, name="dashboard"),
    path("jobs/", views.job_list, name="job_list"),
    path("jobs/new/", views.job_create, name="job_create"),
    path("jobs/<int:pk>/", views.job_detail, name="job_detail"),
    path("jobs/<int:pk>/edit/", views.job_edit, name="job_edit"),
    path("jobs/<int:pk>/revise/", views.job_revise, name="job_revise"),
    path("jobs/<int:pk>/calculate/", views.job_calculate, name="job_calculate"),
    path("jobs/<int:pk>/trial/", views.job_trial, name="job_trial"),
    path("jobs/<int:pk>/submit/", views.job_submit, name="job_submit"),
    path("jobs/<int:pk>/approve/", views.job_approve, name="job_approve"),
    path("jobs/<int:pk>/reject/", views.job_reject, name="job_reject"),
    path("jobs/<int:pk>/release/", views.job_release, name="job_release"),
    path("jobs/<int:pk>/execute/", views.job_execute, name="job_execute"),
    path("jobs/<int:pk>/cancel/", views.job_cancel, name="job_cancel"),
    path("plans/", views.plan_list, name="plan_list"),
    path("reports/", views.report_list, name="report_list"),
    path("jobs/<int:pk>/rev/<int:rev>/plan.svg", views_outputs.plan_svg, name="plan_svg"),
    path("jobs/<int:pk>/rev/<int:rev>/plan/print/", views_outputs.plan_print, name="plan_print"),
    path("jobs/<int:pk>/rev/<int:rev>/summary/print/", views_outputs.summary_print, name="summary_print"),
    path("jobs/<int:pk>/rev/<int:rev>/summary.csv", views_outputs.summary_csv, name="summary_csv"),
    path("jobs/<int:pk>/rev/<int:rev>/comparison/print/", views_outputs.comparison_print, name="comparison_print"),
    path("jobs/<int:pk>/rev/<int:rev>/trail/print/", views_outputs.trail_print, name="trail_print"),
    path("jobs/<int:pk>/rev/<int:rev>/trail.json", views_outputs.trail_json, name="trail_json"),
]
