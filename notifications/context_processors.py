"""Expose unread counts and push configuration to every template.

The context processor is deliberately read-only: rendering a page must never
create a preference row as a side effect. The preference page and the
scheduler create the row when it is genuinely needed.
"""

from __future__ import annotations

from . import push
from .models import Notification, NotificationPreference, default_timezone


def notifications(request):
    user = getattr(request, "user", None)
    base = {
        "unread_notification_count": 0,
        "push_supported": True,
        "push_ready": push.vapid_configured(),
        "vapid_public_key": push.vapid_public_key(),
        "notification_preference": None,
    }
    if user is None or not user.is_authenticated:
        return base

    preference = NotificationPreference.objects.filter(user=user).first()
    if preference is None:
        # An unsaved default so templates can read switches without a write.
        preference = NotificationPreference(timezone=default_timezone())

    base.update(
        {
            "unread_notification_count": Notification.objects.filter(
                user=user, is_read=False
            ).count(),
            "notification_preference": preference,
        }
    )
    return base
