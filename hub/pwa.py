"""Progressive Web App surface: app shell, manifest and root service worker."""

from __future__ import annotations

from pathlib import Path

from django.conf import settings
from django.http import Http404, HttpResponse, JsonResponse
from django.views.decorators.cache import never_cache

APP_DIR = Path(settings.BASE_DIR) / "static" / "app"


def _static(path: str) -> str:
    return f"{settings.STATIC_URL}app/{path}"


@never_cache
def manifest(request):
    data = {
        "name": "Academic Hub",
        "short_name": "Academic Hub",
        "description": (
            "A calm personal workspace for academics, workouts, goals, ideas and money."
        ),
        "id": "/",
        "start_url": "/",
        "scope": "/",
        "display": "standalone",
        "display_override": ["standalone", "minimal-ui"],
        "orientation": "any",
        "background_color": "#0b0d10",
        "theme_color": "#0b0d10",
        "categories": ["education", "productivity", "lifestyle"],
        "lang": "en",
        "icons": [
            {
                "src": _static("icons/icon-192.png"),
                "sizes": "192x192",
                "type": "image/png",
                "purpose": "any",
            },
            {
                "src": _static("icons/icon-512.png"),
                "sizes": "512x512",
                "type": "image/png",
                "purpose": "any",
            },
            {
                "src": _static("icons/icon-maskable-512.png"),
                "sizes": "512x512",
                "type": "image/png",
                "purpose": "maskable",
            },
        ],
        "shortcuts": [
            {"name": "Overview", "short_name": "Overview", "url": "/#overview"},
            {"name": "Academics", "short_name": "Academics", "url": "/#academics"},
            {"name": "Workout", "short_name": "Workout", "url": "/#workout"},
            {"name": "Money", "short_name": "Money", "url": "/#money"},
        ],
    }
    response = JsonResponse(data)
    response["Cache-Control"] = "no-cache"
    return response


@never_cache
def service_worker(request):
    path = APP_DIR / "sw.js"
    if path.exists():
        body = path.read_text(encoding="utf-8")
    else:  # Safe fallback while the frontend has not been built yet.
        body = (
            "self.addEventListener('install', () => self.skipWaiting());\n"
            "self.addEventListener('activate', (e) => e.waitUntil(self.clients.claim()));\n"
        )
    response = HttpResponse(body, content_type="application/javascript")
    response["Service-Worker-Allowed"] = "/"
    response["Cache-Control"] = "no-cache, no-store, must-revalidate"
    return response


@never_cache
def app_shell(request):
    """Serve the built React shell for every non-API route."""

    path = APP_DIR / "index.html"
    if not path.exists():
        raise Http404(
            "The frontend has not been built. Run 'npm run build' in frontend/."
        )
    response = HttpResponse(path.read_text(encoding="utf-8"), content_type="text/html")
    response["Cache-Control"] = "no-cache"
    return response


def healthz(request):
    return HttpResponse("ok", content_type="text/plain")
