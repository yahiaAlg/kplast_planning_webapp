from django.urls import path

from estimation import views, views_outputs

app_name = "estimation"
urlpatterns = [
    path("estimates/", views.estimate_list, name="estimate_list"),
    path("estimates/new/", views.estimate_create, name="estimate_create"),
    path("estimates/<int:pk>/", views.estimate_detail, name="estimate_detail"),
    path("estimates/<int:pk>/print/", views_outputs.estimate_print, name="estimate_print"),
    path("estimates/<int:pk>/export.csv", views_outputs.estimate_csv, name="estimate_csv"),
    path("rates/", views.rate_list, name="rate_list"),
    path("rates/new/", views.rate_create, name="rate_create"),
    path("rates/<int:pk>/", views.rate_edit, name="rate_edit"),
    path("prices/", views.price_list, name="price_list"),
    path("prices/new/", views.price_create, name="price_create"),
    path("prices/<int:pk>/", views.price_edit, name="price_edit"),
    path("machines/", views.machine_list, name="machine_list"),
    path("machines/new/", views.machine_create, name="machine_create"),
    path("machines/<int:pk>/", views.machine_detail, name="machine_detail"),
    path("machines/<int:pk>/edit/", views.machine_edit, name="machine_edit"),
    path("machines/<int:machine_pk>/profiles/new/", views.profile_create, name="profile_create"),
    path("machines/profiles/<int:pk>/", views.profile_edit, name="profile_edit"),
]
