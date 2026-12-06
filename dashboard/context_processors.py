"""Workspace context shared by every rendered page."""

from django.conf import settings
from django.urls import reverse
from django.utils import timezone

from .navigation import NAV_ITEMS


def workspace(request):
    """Expose branding, navigation and the current date to templates."""

    path = request.path
    nav_items = []

    for item in NAV_ITEMS:
        url = reverse(item.url_name)
        active = path == url or any(
            path == prefix or path.startswith(prefix)
            for prefix in item.active_prefixes
        )
        nav_items.append(
            {
                "label": item.label,
                "slug": item.slug,
                "icon": item.icon,
                "description": item.description,
                "url": url,
                "available": item.available,
                "active": active,
            }
        )

    return {
        # ``site_name`` is injected by Django's LoginView, so use a distinct key.
        "workspace_name": settings.SITE_NAME,
        "app_phase": settings.APP_PHASE,
        "app_version": settings.APP_VERSION,
        "nav_items": nav_items,
        "today": timezone.localtime(),
    }
