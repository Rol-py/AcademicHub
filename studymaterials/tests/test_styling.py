"""Regression tests for the study-material card palette and layout."""

from __future__ import annotations

from pathlib import Path

from django.test import SimpleTestCase

from ..models import CARD_COLORS

CSS_PATH = Path(__file__).resolve().parents[2] / "static" / "css" / "app.css"


class StudyMaterialStylesTests(SimpleTestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        css = CSS_PATH.read_text(encoding="utf-8")
        cls.block = css.split("/* ---------- Study materials ---------- */", 1)[1]

    def test_every_model_color_has_a_css_palette(self):
        for color in CARD_COLORS:
            with self.subTest(color=color):
                self.assertIn(f".material-card--{color}", self.block)

    def test_card_colors_are_derived_from_theme_tokens(self):
        self.assertIn("rgba(var(--material-rgb)", self.block)
        self.assertIn("background-color: var(--panel)", self.block)
        self.assertIn("color: var(--text)", self.block)
        self.assertIn("border: 1px solid rgba(var(--material-rgb)", self.block)

    def test_card_grid_is_responsive(self):
        self.assertIn(
            "grid-template-columns: repeat(auto-fill, minmax(232px, 1fr))",
            self.block,
        )
        self.assertIn("@media (max-width: 720px)", self.block)
        self.assertIn("@media (max-width: 420px)", self.block)
