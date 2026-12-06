"""URL routing for analytics and the daily review."""

from django.urls import path

from . import views

app_name = "analytics"

urlpatterns = [
    path("analytics/", views.home, name="home"),
    path("analytics/review/", views.review, name="review"),
    path("analytics/review/history/", views.review_history, name="review_history"),
]
