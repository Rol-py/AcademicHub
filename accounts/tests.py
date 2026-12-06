"""Tests for authentication, session handling and access control."""

from django.conf import settings
from django.contrib.auth import get_user_model
from django.test import Client, TestCase
from django.urls import reverse

User = get_user_model()

PASSWORD = "Phase1-Demo-Pass-2026"


class AuthenticationTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = User.objects.create_user(
            username="student",
            email="student@example.com",
            password=PASSWORD,
            first_name="Aarav",
        )

    def test_login_page_renders(self):
        response = self.client.get(reverse("accounts:login"))

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "accounts/login.html")
        self.assertContains(response, "Sign in to your workspace")
        self.assertContains(response, 'name="csrfmiddlewaretoken"')

    def test_login_page_uses_workspace_branding(self):
        response = self.client.get(reverse("accounts:login"))

        self.assertContains(response, "Sign in · Academic Hub")
        self.assertContains(response, f"Academic Hub v{settings.APP_VERSION}")

    def test_login_page_has_no_phase_branding(self):
        response = self.client.get(reverse("accounts:login"))

        self.assertNotContains(response, "Phase 7")
        self.assertNotContains(response, "Local-first")

    def test_login_with_valid_credentials_redirects_to_dashboard(self):
        response = self.client.post(
            reverse("accounts:login"),
            {"username": "student", "password": PASSWORD},
        )

        self.assertRedirects(response, reverse("dashboard:home"))
        self.assertEqual(int(self.client.session["_auth_user_id"]), self.user.pk)

    def test_login_success_message_is_shown(self):
        response = self.client.post(
            reverse("accounts:login"),
            {"username": "student", "password": PASSWORD},
            follow=True,
        )

        self.assertContains(response, "Welcome back, Aarav")

    def test_login_honours_next_parameter(self):
        target = reverse("preferences:home")

        response = self.client.post(
            f"{reverse('accounts:login')}?next={target}",
            {"username": "student", "password": PASSWORD, "next": target},
        )

        self.assertRedirects(response, target)

    def test_invalid_credentials_show_an_error(self):
        response = self.client.post(
            reverse("accounts:login"),
            {"username": "student", "password": "wrong-password"},
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Please enter a correct username and password")

    def test_authenticated_user_is_redirected_away_from_login(self):
        self.client.force_login(self.user)

        response = self.client.get(reverse("accounts:login"))

        self.assertRedirects(response, reverse("dashboard:home"))

    def test_login_post_requires_csrf_token(self):
        csrf_client = Client(enforce_csrf_checks=True)

        response = csrf_client.post(
            reverse("accounts:login"),
            {"username": "student", "password": PASSWORD},
        )

        self.assertEqual(response.status_code, 403)

    def test_logout_requires_post(self):
        self.client.force_login(self.user)

        response = self.client.get(reverse("accounts:logout"))

        self.assertEqual(response.status_code, 405)
        self.assertIn("_auth_user_id", self.client.session)

    def test_logout_via_post_clears_the_session(self):
        self.client.force_login(self.user)

        response = self.client.post(reverse("accounts:logout"))

        self.assertRedirects(response, reverse("accounts:login"))
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_logout_shows_confirmation_message(self):
        self.client.force_login(self.user)

        response = self.client.post(reverse("accounts:logout"), follow=True)

        self.assertContains(response, "You have been signed out")
