"""URL routing for notifications, push endpoints and the PWA surface."""

from django.urls import path

from . import pwa, views

app_name = "notifications"

urlpatterns = [
    # Progressive web app (served from the root scope).
    path("manifest.webmanifest", pwa.manifest, name="manifest"),
    path("service-worker.js", pwa.service_worker, name="service_worker"),
    path("offline/", pwa.offline, name="offline"),
    path("healthz/", pwa.healthz, name="healthz"),
    # Bare ``/health`` alias so external uptime monitors stop logging 404s.
    path("health", pwa.healthz, name="health"),
    # Notification history.
    path("notifications/", views.notification_list, name="list"),
    path("notifications/read-all/", views.notifications_mark_all_read, name="read_all"),
    path("notifications/preferences/", views.preferences, name="preferences"),
    path("notifications/devices/", views.devices, name="devices"),
    path("notifications/devices/<int:pk>/rename/", views.device_rename, name="device_rename"),
    path(
        "notifications/devices/<int:pk>/deactivate/",
        views.device_deactivate,
        name="device_deactivate",
    ),
    path(
        "notifications/devices/<int:pk>/activate/",
        views.device_activate,
        name="device_activate",
    ),
    path(
        "notifications/devices/<int:pk>/delete/",
        views.device_delete,
        name="device_delete",
    ),
    path("notifications/subscribe/", views.subscribe, name="subscribe"),
    path("notifications/unsubscribe/", views.unsubscribe, name="unsubscribe"),
    path("notifications/vapid-key/", views.vapid_public_key, name="vapid_key"),
    path("notifications/test/", views.test_push, name="test_push"),
    path("notifications/<int:pk>/", views.notification_detail, name="detail"),
    path("notifications/<int:pk>/read/", views.notification_read, name="read"),
    path("notifications/<int:pk>/unread/", views.notification_unread, name="unread"),
]
