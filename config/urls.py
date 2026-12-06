"""Root URL configuration.

The Django application now serves a REST API and the built React app. The old
template routes were intentionally removed as part of the product redesign.
"""

from django.contrib import admin
from django.urls import include, path, re_path

from hub import pwa

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/", include("hub.urls")),
    path("manifest.webmanifest", pwa.manifest, name="manifest"),
    path("sw.js", pwa.service_worker, name="service-worker"),
    path("healthz/", pwa.healthz, name="healthz"),
    re_path(
        r"^(?!api/|admin/|static/|manifest\.webmanifest|sw\.js|healthz/).*$",
        pwa.app_shell,
        name="app-shell",
    ),
]
