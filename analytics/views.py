"""Views for the analytics dashboard and the evening daily review."""

from __future__ import annotations

from datetime import datetime, timedelta

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import timezone

from .forms import DailyReviewForm
from .models import DailyReview
from .services import (
    PERIODS,
    build_summary,
    day_review_data,
    headline_summaries,
)


def _parse_date(value: str | None):
    if not value:
        return None
    try:
        return datetime.strptime(value, "%Y-%m-%d").date()
    except ValueError:
        return None


@login_required
def home(request):
    """The analytics dashboard with daily, weekly and monthly summaries."""

    period = request.GET.get("period", "weekly")
    if period not in PERIODS:
        period = "weekly"

    today = timezone.localdate()
    summary = build_summary(period, today)

    return render(
        request,
        "analytics/home.html",
        {
            "summary": summary,
            "headlines": headline_summaries(today),
            "periods": [
                {"key": key, "label": label} for key, label in (
                    ("daily", "Daily"),
                    ("weekly", "Weekly"),
                    ("monthly", "Monthly"),
                )
            ],
            "active_period": period,
            "today": today,
        },
    )


@login_required
def review(request):
    """The evening review: what happened, what was learned, what is next."""

    today = timezone.localdate()
    day = _parse_date(request.GET.get("date")) or today
    instance = DailyReview.objects.filter(user=request.user, date=day).first()
    form = DailyReviewForm(request.POST or None, instance=instance)

    if request.method == "POST" and form.is_valid():
        entry = form.save(commit=False)
        entry.user = request.user
        entry.date = day
        entry.save()
        messages.success(request, f"Review for {day:%a %d %b %Y} saved.")
        return redirect(f"{reverse('analytics:review')}?date={day.isoformat()}")

    return render(
        request,
        "analytics/review.html",
        {
            "form": form,
            "day": day,
            "is_today": day == today,
            "prev_day": day - timedelta(days=1),
            "next_day": day + timedelta(days=1),
            "review": instance,
            "review_data": day_review_data(day),
            "history_count": DailyReview.objects.filter(user=request.user).count(),
        },
    )


@login_required
def review_history(request):
    """Every saved evening review, newest first."""

    reviews = DailyReview.objects.filter(user=request.user)
    return render(
        request,
        "analytics/review_history.html",
        {
            "reviews": reviews,
            "review_count": reviews.count(),
        },
    )
