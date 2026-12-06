"""Authentication views for Academic Hub."""

from django.contrib import messages
from django.contrib.auth.views import LoginView, LogoutView
from django.urls import reverse

from .forms import AcademicAuthenticationForm


class AcademicLoginView(LoginView):
    """Sign-in screen for the workspace."""

    template_name = "accounts/login.html"
    form_class = AcademicAuthenticationForm
    redirect_authenticated_user = True

    def form_valid(self, form):
        user = form.get_user()
        display_name = user.get_short_name() or user.get_username()
        messages.success(self.request, f"Welcome back, {display_name}.")
        return super().form_valid(form)

    def get_success_url(self):
        """Honour the user's chosen landing page, then the next parameter.

        ``default_landing_page`` is a real setting: choosing "Tasks and projects"
        in Settings takes you there straight after signing in.
        """

        if self.request.POST.get("next") or self.request.GET.get("next"):
            return super().get_success_url()

        preference = None
        try:
            from preferences.models import UserPreference

            preference = UserPreference.objects.filter(user=self.request.user).first()
        except Exception:  # pragma: no cover - preferences app always installed
            preference = None

        if preference is not None:
            return reverse(preference.landing_url_name)
        return super().get_success_url()


class AcademicLogoutView(LogoutView):
    """POST-only sign-out endpoint (GET requests receive a 405 response)."""

    next_page = "accounts:login"

    def post(self, request, *args, **kwargs):
        messages.success(request, "You have been signed out.")
        return super().post(request, *args, **kwargs)
