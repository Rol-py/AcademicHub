"""Views for notification history, preferences, devices and push endpoints."""

from __future__ import annotations

import json

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import require_POST

from . import push, services
from .forms import DeviceSubscriptionForm, NotificationPreferenceForm
from .models import (
    CATEGORY_CHOICES,
    STATUS_CHOICES,
    DeviceSubscription,
    Notification,
    NotificationPreference,
)


def _json_body(request) -> dict:
    if not request.body:
        return {}
    try:
        data = json.loads(request.body.decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        return {}
    return data if isinstance(data, dict) else {}


# ---------------------------------------------------------------------------
# History
# ---------------------------------------------------------------------------


@login_required
def notification_list(request):
    """In-app notification history with status and category filters."""

    notifications = Notification.objects.filter(user=request.user)

    query = request.GET.get("q", "").strip()
    selected_status = request.GET.get("status", "").strip()
    selected_category = request.GET.get("category", "").strip()
    unread_only = request.GET.get("unread") == "1"

    if selected_status in dict(STATUS_CHOICES):
        notifications = notifications.filter(status=selected_status)
    else:
        selected_status = ""
    if selected_category in dict(CATEGORY_CHOICES):
        notifications = notifications.filter(category=selected_category)
    else:
        selected_category = ""
    if unread_only:
        notifications = notifications.filter(is_read=False)
    if query:
        from django.db.models import Q

        notifications = notifications.filter(
            Q(title__icontains=query) | Q(body__icontains=query)
        )

    base = Notification.objects.filter(user=request.user)
    context = {
        "notification_tab": "history",
        "notifications": notifications[:200],
        "query": query,
        "selected_status": selected_status,
        "selected_category": selected_category,
        "unread_only": unread_only,
        "status_choices": STATUS_CHOICES,
        "category_choices": CATEGORY_CHOICES,
        "total_count": base.count(),
        "unread_count": base.filter(is_read=False).count(),
        "pending_count": base.filter(status="pending").count(),
        "sent_count": base.filter(status="sent").count(),
        "problem_count": base.filter(status__in=("failed", "skipped")).count(),
        "push_ready": push.vapid_configured(),
        "device_count": DeviceSubscription.objects.filter(
            user=request.user, is_active=True
        ).count(),
        "preference": NotificationPreference.for_user(request.user),
    }
    return render(request, "notifications/notification_list.html", context)


@login_required
def notification_detail(request, pk: int):
    notification = get_object_or_404(
        Notification.objects.prefetch_related("deliveries__subscription"),
        pk=pk,
        user=request.user,
    )
    notification.mark_read()
    return render(
        request,
        "notifications/notification_detail.html",
        {
            "notification_tab": "history",
            "notification": notification,
            "deliveries": notification.deliveries.all(),
        },
    )


@login_required
@require_POST
def notification_read(request, pk: int):
    notification = get_object_or_404(Notification, pk=pk, user=request.user)
    notification.mark_read()
    messages.success(request, "Marked as read.")
    return redirect(_safe_next(request, reverse("notifications:list")))


@login_required
@require_POST
def notification_unread(request, pk: int):
    notification = get_object_or_404(Notification, pk=pk, user=request.user)
    notification.mark_unread()
    messages.success(request, "Marked as unread.")
    return redirect(_safe_next(request, reverse("notifications:list")))


@login_required
@require_POST
def notifications_mark_all_read(request):
    count = services.mark_all_read(request.user)
    if count:
        messages.success(request, f"Marked {count} notification(s) as read.")
    else:
        messages.info(request, "There was nothing unread.")
    return redirect(_safe_next(request, reverse("notifications:list")))


def _safe_next(request, fallback: str) -> str:
    from django.utils.http import url_has_allowed_host_and_scheme

    candidate = request.POST.get("next") or request.GET.get("next") or ""
    if candidate and url_has_allowed_host_and_scheme(
        candidate,
        allowed_hosts={request.get_host()},
        require_https=request.is_secure(),
    ):
        return candidate
    return fallback


# ---------------------------------------------------------------------------
# Preferences
# ---------------------------------------------------------------------------


@login_required
@ensure_csrf_cookie
def preferences(request):
    preference = NotificationPreference.for_user(request.user)
    form = NotificationPreferenceForm(request.POST or None, instance=preference)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Notification preferences saved.")
        return redirect("notifications:preferences")

    return render(
        request,
        "notifications/preferences.html",
        {
            "notification_tab": "preferences",
            "form": form,
            "preference": preference,
            "push_ready": push.vapid_configured(),
            "vapid_public_key": push.vapid_public_key(),
            "device_count": DeviceSubscription.objects.filter(
                user=request.user, is_active=True
            ).count(),
        },
    )


# ---------------------------------------------------------------------------
# Devices
# ---------------------------------------------------------------------------


@login_required
@ensure_csrf_cookie
def devices(request):
    subscriptions = DeviceSubscription.objects.filter(user=request.user)
    rename_form = DeviceSubscriptionForm()
    return render(
        request,
        "notifications/devices.html",
        {
            "notification_tab": "devices",
            "subscriptions": subscriptions,
            "rename_form": rename_form,
            "push_ready": push.vapid_configured(),
            "vapid_public_key": push.vapid_public_key(),
            "active_count": subscriptions.filter(is_active=True).count(),
            "inactive_count": subscriptions.filter(is_active=False).count(),
        },
    )


@login_required
def device_rename(request, pk: int):
    subscription = get_object_or_404(DeviceSubscription, pk=pk, user=request.user)
    form = DeviceSubscriptionForm(request.POST or None, instance=subscription)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Device renamed.")
        return redirect("notifications:devices")
    return render(
        request,
        "notifications/device_form.html",
        {
            "notification_tab": "devices",
            "form": form,
            "subscription": subscription,
        },
    )


@login_required
@require_POST
def device_deactivate(request, pk: int):
    subscription = get_object_or_404(DeviceSubscription, pk=pk, user=request.user)
    subscription.deactivate("Deactivated from the device list.")
    messages.success(request, f"{subscription.display_label} will no longer receive push.")
    return redirect("notifications:devices")


@login_required
@require_POST
def device_activate(request, pk: int):
    subscription = get_object_or_404(DeviceSubscription, pk=pk, user=request.user)
    subscription.is_active = True
    subscription.failure_count = 0
    subscription.last_error = ""
    subscription.save(
        update_fields=["is_active", "failure_count", "last_error", "updated_at"]
    )
    messages.success(request, f"{subscription.display_label} is active again.")
    return redirect("notifications:devices")


@login_required
@require_POST
def device_delete(request, pk: int):
    subscription = get_object_or_404(DeviceSubscription, pk=pk, user=request.user)
    label = subscription.display_label
    subscription.delete()
    messages.success(request, f"Removed {label} from this account.")
    return redirect("notifications:devices")


# ---------------------------------------------------------------------------
# Push endpoints (called by the browser)
# ---------------------------------------------------------------------------


@login_required
@require_POST
def subscribe(request):
    """Register or refresh a browser push subscription."""

    data = _json_body(request)
    endpoint = (data.get("endpoint") or "").strip()
    keys = data.get("keys") or {}
    p256dh = (keys.get("p256dh") or "").strip()
    auth = (keys.get("auth") or "").strip()

    if not endpoint or not p256dh or not auth:
        return JsonResponse(
            {"ok": False, "error": "The push subscription is incomplete."}, status=400
        )

    subscription, created = DeviceSubscription.objects.get_or_create(
        endpoint=endpoint,
        defaults={
            "user": request.user,
            "p256dh": p256dh,
            "auth": auth,
            "user_agent": (request.META.get("HTTP_USER_AGENT") or "")[:300],
        },
    )
    if not created:
        subscription.user = request.user
        subscription.p256dh = p256dh
        subscription.auth = auth
        subscription.is_active = True
        subscription.user_agent = (request.META.get("HTTP_USER_AGENT") or "")[:300]
        subscription.last_error = ""
        subscription.save(
            update_fields=[
                "user",
                "p256dh",
                "auth",
                "is_active",
                "user_agent",
                "last_error",
                "updated_at",
            ]
        )

    return JsonResponse(
        {
            "ok": True,
            "id": subscription.pk,
            "label": subscription.display_label,
            "created": created,
        }
    )


@login_required
@require_POST
def unsubscribe(request):
    """Deactivate a subscription the browser has revoked."""

    data = _json_body(request)
    endpoint = (data.get("endpoint") or "").strip()
    if not endpoint:
        return JsonResponse({"ok": False, "error": "No endpoint supplied."}, status=400)

    updated = DeviceSubscription.objects.filter(
        user=request.user, endpoint=endpoint
    ).update(is_active=False, last_error="Unsubscribed from the browser.", updated_at=timezone.now())
    return JsonResponse({"ok": True, "updated": updated})


@login_required
def vapid_public_key(request):
    """Expose the public VAPID key so the browser can subscribe."""

    return JsonResponse(
        {"ok": True, "key": push.vapid_public_key(), "configured": push.vapid_configured()}
    )


@login_required
@require_POST
def test_push(request):
    """Queue and immediately attempt one test notification."""

    notification = services.create_test_notification(request.user)
    outcome = services.deliver_notification(notification)
    if outcome["status"] == "sent":
        messages.success(
            request,
            "Test notification sent. Check your device; it may take a few seconds.",
        )
    else:
        messages.warning(
            request,
            f"Test notification was not delivered ({outcome['status']}): "
            f"{notification.last_error or 'no active device or keys.'}",
        )
    return redirect("notifications:devices")
