"""Django admin registration for notification records."""

from django.contrib import admin

from .models import (
    DeviceSubscription,
    Notification,
    NotificationDelivery,
    NotificationPreference,
)


@admin.register(NotificationPreference)
class NotificationPreferenceAdmin(admin.ModelAdmin):
    list_display = ("user", "timezone", "push_enabled", "quiet_hours_enabled", "updated_at")
    list_filter = ("push_enabled", "quiet_hours_enabled", "timezone")
    search_fields = ("user__username", "user__email")
    autocomplete_fields = ("user",)


@admin.register(DeviceSubscription)
class DeviceSubscriptionAdmin(admin.ModelAdmin):
    list_display = (
        "display_label",
        "user",
        "is_active",
        "failure_count",
        "last_success_at",
        "last_failure_at",
    )
    list_filter = ("is_active",)
    search_fields = ("device_label", "endpoint", "user__username")
    autocomplete_fields = ("user",)
    readonly_fields = (
        "endpoint",
        "p256dh",
        "auth",
        "user_agent",
        "failure_count",
        "last_success_at",
        "last_failure_at",
        "last_error",
        "created_at",
        "updated_at",
    )


class NotificationDeliveryInline(admin.TabularInline):
    model = NotificationDelivery
    extra = 0
    fields = ("subscription", "status", "attempts", "http_status", "error", "sent_at")
    readonly_fields = fields
    can_delete = False

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(Notification)
class NotificationAdmin(admin.ModelAdmin):
    list_display = (
        "title",
        "category",
        "user",
        "scheduled_for",
        "status",
        "is_read",
        "attempts",
    )
    list_filter = ("status", "category", "is_read")
    search_fields = ("title", "body", "dedupe_key", "user__username")
    autocomplete_fields = ("user",)
    date_hierarchy = "scheduled_for"
    ordering = ("-scheduled_for",)
    readonly_fields = ("created_at", "updated_at", "dedupe_key")
    inlines = (NotificationDeliveryInline,)


@admin.register(NotificationDelivery)
class NotificationDeliveryAdmin(admin.ModelAdmin):
    list_display = ("notification", "subscription", "status", "attempts", "http_status", "sent_at")
    list_filter = ("status",)
    search_fields = ("notification__title", "subscription__device_label", "error")
    ordering = ("-updated_at",)
