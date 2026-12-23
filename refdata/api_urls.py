from django.urls import path

from refdata import views_api

app_name = "psf_api"
urlpatterns = [
    path("psf/generate/", views_api.psf_generate, name="psf_generate"),
    path("psf/parse/", views_api.psf_parse, name="psf_parse"),
]
