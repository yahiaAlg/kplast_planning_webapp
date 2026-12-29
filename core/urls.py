from django.urls import path

from core import views

app_name = "core"
urlpatterns = [
    path("accounts/login/", views.login_view, name="login"),
    path("accounts/logout/", views.logout_view, name="logout"),
    path("theme/", views.set_theme, name="set_theme"),
    path("display-mode/", views.set_display_mode, name="set_display_mode"),
    path("company/", views.company_information, name="company_information"),
    path("company/logo/", views.company_logo, name="company_logo"),
    path("records/<str:label>/<int:pk>/delete/", views.record_delete, name="record_delete"),
    path("records/<str:label>/<int:pk>/approve/", views.record_approve, name="record_approve"),
    path("quick/<str:key>/", views.quick_add, name="quick_add"),
    path("audit/", views.audit_log, name="audit_log"),
]
