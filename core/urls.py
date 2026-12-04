"""Root URL configuration for RetinaXAI."""

from django.conf import settings
from django.contrib import admin
from django.urls import include, path, re_path
from django.views.static import serve

urlpatterns = [
    path("admin/", admin.site.urls),
    path("", include("screening.urls")),
    # Serve uploaded fundus and Grad-CAM images in both dev and Docker/HF Spaces
    re_path(r"^media/(?P<path>.*)$", serve, {"document_root": settings.MEDIA_ROOT}),
]
