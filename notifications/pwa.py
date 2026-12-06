"""Progressive-web-app surface: manifest, service worker and offline page.

The manifest and service worker are served from the site root so the worker
controls the whole origin. The service worker is sent with
``Service-Worker-Allowed: /`` and a JavaScript content type, which browsers
require before they will register it from a nested path.
"""

from __future__ import annotations

from django.conf import settings
from django.http import HttpResponse, JsonResponse
from django.shortcuts import render
from django.views.decorators.cache import never_cache


def _icon(name: str) -> str:
    return f"{settings.STATIC_URL}img/{name}"


@never_cache
def manifest(request):
    """Return the web app manifest as JSON."""

    data = {
        "name": f"{settings.SITE_NAME} — student workspace",
        "short_name": settings.SITE_NAME,
        "description": (
            "Timetable, calendar, study planner, notes and reminders in one "
            "calm workspace."
        ),
        "id": "/",
        "start_url": "/",
        "scope": "/",
        "display": "standalone",
        "orientation": "any",
        "background_color": "#070b12",
        "theme_color": "#070b12",
        "categories": ["education", "productivity"],
        "lang": "en",
        "icons": [
            {
                "src": _icon("pwa-192.png"),
                "sizes": "192x192",
                "type": "image/png",
                "purpose": "any",
            },
            {
                "src": _icon("pwa-512.png"),
                "sizes": "512x512",
                "type": "image/png",
                "purpose": "any",
            },
            {
                "src": _icon("pwa-maskable-512.png"),
                "sizes": "512x512",
                "type": "image/png",
                "purpose": "maskable",
            },
        ],
        "shortcuts": [
            {"name": "Dashboard", "url": "/"},
            {"name": "Timetable", "url": "/timetable/"},
            {"name": "Study planner", "url": "/planner/"},
            {"name": "Notifications", "url": "/notifications/"},
        ],
    }
    return JsonResponse(data)


@never_cache
def service_worker(request):
    """Serve the service worker from the root scope."""

    response = render(
        request,
        "notifications/service_worker.js",
        {
            "static_url": settings.STATIC_URL,
            "cache_name": f"academic-hub-{settings.APP_VERSION}",
            "asset_version": settings.APP_VERSION,
        },
        content_type="application/javascript",
    )
    response["Service-Worker-Allowed"] = "/"
    response["Cache-Control"] = "no-cache, no-store, must-revalidate"
    return response


def offline(request):
    """A small, dependency-free page shown when the network is unavailable."""

    response = render(request, "notifications/offline.html")
    response["Cache-Control"] = "no-cache"
    return response


def healthz(request):
    """A tiny readiness probe useful for the scheduler and uptime checks."""

    return HttpResponse("ok", content_type="text/plain")
