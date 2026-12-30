from django.urls import path

from cutting import views_api

app_name = "calc_api"
urlpatterns = [
    path("calc/preview/", views_api.calc_preview, name="calc_preview"),
    path("calc/compare/", views_api.calc_compare, name="calc_compare"),
    path("psf/check/", views_api.psf_check, name="psf_check"),
    path("materials/search/", views_api.material_search, name="material_search"),
]
