"""Django admin registration for daily reviews."""

from django.contrib import admin

from .models import DailyReview


@admin.register(DailyReview)
class DailyReviewAdmin(admin.ModelAdmin):
    list_display = ("date", "user", "filled_count", "updated_at")
    list_filter = ("date", "user")
    search_fields = ("planned", "completed", "missed", "learned", "improve", "tomorrow")
    date_hierarchy = "date"
    ordering = ("-date",)

    @admin.display(description="Answered")
    def filled_count(self, obj):
        return obj.filled_count
