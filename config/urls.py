"""Uploads are not served from MEDIA_URL: drawings and the logo go through signed-in views."""
from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/v1/", include("refdata.api_urls")),
    path("api/v1/", include("cutting.api_urls")),
    path("", include("core.urls")),
    path("", include("refdata.urls")),
    path("", include("cutting.urls")),
    path("", include("estimation.urls")),
]
