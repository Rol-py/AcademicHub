"""Tests that the colour appearance is applied consistently everywhere.

The theme is resolved in the browser before the first paint by an inline script
(``partials/theme_boot.html``) and styled entirely through tokens in
``static/css/app.css``. These tests check that every shell ships the script, that
the account preference flows into it, that the quick toggle is present, and that
the stylesheet really carries every palette.
"""

from __future__ import annotations

from pathlib import Path

from django.contrib.auth import get_user_model
from django.template.loader import render_to_string
from django.test import TestCase
from django.urls import reverse

from ..models import UserPreference

User = get_user_model()

PASSWORD = "Phase7-Demo-Pass-2026"

CSS_PATH = Path(__file__).resolve().parents[2] / "static" / "css" / "app.css"


class ThemeBootTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = User.objects.create_user(username="student", password=PASSWORD)

    def setUp(self):
        self.client.force_login(self.user)

    def test_signed_in_pages_ship_the_pre_paint_script(self):
        pages = [
            reverse("dashboard:home"),
            reverse("tasks:home"),
            reverse("studymaterials:home"),
            reverse("preferences:appearance"),
            reverse("academics:calendar"),
        ]

        for url in pages:
            with self.subTest(url=url):
                response = self.client.get(url)

                self.assertContains(response, "academicHubTheme")
                self.assertContains(response, "data-theme-preference")

    def test_the_login_page_ships_the_pre_paint_script(self):
        self.client.logout()

        response = self.client.get(reverse("accounts:login"))

        self.assertContains(response, "academicHubTheme")
        self.assertContains(response, 'data-theme-preference')

    def test_the_404_page_ships_the_pre_paint_script(self):
        response = self.client.get("/definitely-not-a-page/")

        self.assertEqual(response.status_code, 404)
        self.assertContains(response, "academicHubTheme", status_code=404)

    def test_the_500_template_ships_the_pre_paint_script(self):
        html = render_to_string("500.html")

        self.assertIn("academicHubTheme", html)
        self.assertIn('data-theme-preference', html)

    def test_the_offline_page_ships_the_pre_paint_script(self):
        html = render_to_string("notifications/offline.html")

        self.assertIn("academicHubTheme", html)

    def test_the_account_preference_is_the_fallback_in_the_script(self):
        UserPreference.objects.create(user=self.user, theme="azure")

        response = self.client.get(reverse("dashboard:home"))

        self.assertContains(response, '|| "azure"')

    def test_the_default_fallback_is_dark(self):
        response = self.client.get(reverse("dashboard:home"))

        self.assertContains(response, '|| "dark"')

    def test_the_boot_script_sets_the_theme_family(self):
        response = self.client.get(reverse("dashboard:home"))

        self.assertContains(response, "data-theme-mode")

    def test_the_color_scheme_meta_offers_both_themes(self):
        response = self.client.get(reverse("dashboard:home"))

        self.assertContains(response, 'name="color-scheme" content="dark light"')

    def test_the_quick_toggle_is_present_and_wired_to_the_endpoint(self):
        response = self.client.get(reverse("dashboard:home"))

        self.assertContains(response, "data-theme-toggle")
        self.assertContains(
            response, reverse("preferences:theme")
        )


class StylesheetThemeTests(TestCase):
    def test_stylesheet_defines_every_palette(self):
        css = CSS_PATH.read_text(encoding="utf-8")

        for value in ("light", "cream", "azure", "emerald"):
            with self.subTest(value=value):
                self.assertIn(f'[data-theme="{value}"]', css)

        self.assertIn("color-scheme: light", css)
        self.assertIn("color-scheme: dark", css)

    def test_stylesheet_defines_the_border_tokens(self):
        css = CSS_PATH.read_text(encoding="utf-8")

        # These were lost in the Phase 7 refactor; every panel border needs them.
        self.assertIn("--border:", css)
        self.assertIn("--border-strong:", css)

    def test_stylesheet_has_no_hardcoded_dark_surface_left(self):
        css = CSS_PATH.read_text(encoding="utf-8")

        # The dark panel backgrounds must be tokens, not literals.
        self.assertNotIn("background: #101a27", css)
        self.assertNotIn("background: #070b12", css)

    def test_stylesheet_keeps_the_sidebar_flat(self):
        css = CSS_PATH.read_text(encoding="utf-8")

        # The aside must not cast a shadow (or darken its own footer) in any
        # palette, especially the light ones.
        self.assertIn(".sidebar,", css)
        self.assertIn(".sidebar *", css)
        self.assertIn("box-shadow: none !important;", css)
        self.assertNotIn("box-shadow: 24px 0 60px -48px", css)
        self.assertNotIn("box-shadow: 40px 0 80px -40px", css)
        self.assertNotIn("rgba(0, 0, 0, 0.16)", css)

    def test_every_palette_overrides_the_core_tokens(self):
        css = CSS_PATH.read_text(encoding="utf-8")

        for value in ("light", "cream", "azure", "emerald"):
            with self.subTest(value=value):
                block = css.split(f'[data-theme="{value}"]', 1)[1]
                self.assertIn("--bg:", block)
                self.assertIn("--panel:", block)
                self.assertIn("--text:", block)
