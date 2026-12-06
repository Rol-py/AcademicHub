from django.urls import path

from . import views
from .navigation import MODULES

app_name = "dashboard"

urlpatterns = [
    path("", views.home, name="home"),
    path("search/", views.search, name="search"),
]

# Every planned destination gets a real, bookmarkable URL from day one.
for _slug in MODULES:
    urlpatterns.append(
        path(
            f"{_slug}/",
            views.module_placeholder,
            {"slug": _slug},
            name=f"module_{_slug}",
        )
    )
