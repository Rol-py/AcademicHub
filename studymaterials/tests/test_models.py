"""Tests for the persisted study-material records."""

from __future__ import annotations

from django.core.exceptions import ValidationError
from django.test import TestCase

from ..models import CARD_COLORS, StudyMaterial

DRIVE_URL = "https://drive.google.com/file/d/1ModelTestToken/view?usp=sharing"


class StudyMaterialModelTests(TestCase):
    def test_material_stores_the_name_and_link(self):
        material = StudyMaterial.objects.create(name="Signals notes", drive_url=DRIVE_URL)

        self.assertEqual(str(material), "Signals notes")
        self.assertEqual(material.drive_url, DRIVE_URL)
        self.assertEqual(material.color, CARD_COLORS[0])
        self.assertEqual(StudyMaterial.objects.count(), 1)

    def test_clean_normalises_whitespace(self):
        material = StudyMaterial(name="  Analog   notes  ", drive_url=f"  {DRIVE_URL}  ")
        material.clean()

        self.assertEqual(material.name, "Analog notes")
        self.assertEqual(material.drive_url, DRIVE_URL)

    def test_save_normalises_whitespace(self):
        material = StudyMaterial(name="  Analog   notes  ", drive_url=f"  {DRIVE_URL}  ")
        material.save()
        material.refresh_from_db()

        self.assertEqual(material.name, "Analog notes")
        self.assertEqual(material.drive_url, DRIVE_URL)

    def test_clean_rejects_a_blank_name(self):
        material = StudyMaterial(name="   ", drive_url=DRIVE_URL)

        with self.assertRaises(ValidationError) as raised:
            material.full_clean()

        self.assertIn("name", raised.exception.message_dict)

    def test_clean_rejects_a_non_drive_link(self):
        material = StudyMaterial(name="Notes", drive_url="https://example.com/notes")

        with self.assertRaises(ValidationError) as raised:
            material.full_clean()

        self.assertIn("drive_url", raised.exception.message_dict)

    def test_suggest_color_spreads_across_the_palette(self):
        materials = []
        for index in range(len(CARD_COLORS) + 2):
            materials.append(
                StudyMaterial.objects.create(
                    name=f"Material {index}",
                    drive_url=DRIVE_URL,
                    color=StudyMaterial.suggest_color(),
                )
            )

        self.assertEqual(
            [material.color for material in materials[: len(CARD_COLORS)]],
            list(CARD_COLORS),
        )
        self.assertEqual(materials[len(CARD_COLORS)].color, CARD_COLORS[0])
        self.assertEqual(materials[len(CARD_COLORS) + 1].color, CARD_COLORS[1])

    def test_unknown_color_falls_back_to_a_safe_class(self):
        material = StudyMaterial(name="Notes", drive_url=DRIVE_URL, color="unknown")
        material.save()
        material.refresh_from_db()

        self.assertEqual(material.color, "indigo")
        self.assertEqual(material.color_css, "indigo")
        self.assertEqual(StudyMaterial(name="x", drive_url=DRIVE_URL, color="teal").color_css, "teal")
