"""Expose the user's theme preference to every template.

The context processor is read-only: rendering a page never creates a preference
row. The saved value is one of the five appearance ids (``dark``, ``light``,
``cream``, ``azure``, ``emerald``); the concrete palette is applied in the
browser before the first paint.
"""

from __future__ import annotations

from .models import THEME_DARK, UserPreference, theme_mode


def preferences(request):
    theme = THEME_DARK
    user = getattr(request, "user", None)
    if user is not None and getattr(user, "is_authenticated", False):
        preference = UserPreference.get_for_user(user)
        if preference is not None:
            theme = preference.theme
    return {"theme_preference": theme, "theme_mode": theme_mode(theme)}
