"""Tests for the Study Materials pages and their management actions."""

from __future__ import annotations

from html.parser import HTMLParser

from django.contrib.auth import get_user_model
from django.test import Client, TestCase
from django.urls import reverse

from ..models import CARD_COLORS, StudyMaterial

User = get_user_model()
PASSWORD = "StudyMaterials-Demo-Pass-2026"

DRIVE_URL = "https://drive.google.com/file/d/1SecretCardToken/view?usp=sharing"
DOCS_URL = "https://docs.google.com/document/d/1AnotherSecretToken/edit"


class _TextExtractor(HTMLParser):
    """Collect visible text so tests can prove the raw URL is not displayed."""

    def __init__(self):
        super().__init__()
        self.parts: list[str] = []

    def handle_data(self, data: str) -> None:
        self.parts.append(data)


def visible_text(response) -> str:
    parser = _TextExtractor()
    parser.feed(response.content.decode())
    return " ".join(parser.parts)


class StudyMaterialViewTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = User.objects.create_user(username="student", password=PASSWORD)
        cls.home_url = reverse("studymaterials:home")
        cls.add_url = reverse("studymaterials:create")

    def setUp(self):
        self.client.force_login(self.user)

    def post_material(self, **overrides):
        payload = {"name": "Lecture slides", "drive_url": DRIVE_URL}
        payload.update(overrides)
        return self.client.post(self.add_url, payload)

    # ------------------------------------------------------------------
    # Access control and CSRF
    # ------------------------------------------------------------------

    def test_home_requires_login(self):
        self.client.logout()

        response = self.client.get(self.home_url)

        self.assertRedirects(
            response,
            f"{reverse('accounts:login')}?next={self.home_url}",
        )

    def test_every_management_page_requires_login(self):
        material = StudyMaterial.objects.create(name="Notes", drive_url=DRIVE_URL)
        urls = (
            self.add_url,
            reverse("studymaterials:update", args=[material.pk]),
            reverse("studymaterials:delete", args=[material.pk]),
        )
        self.client.logout()

        for url in urls:
            with self.subTest(url=url):
                response = self.client.get(url)

                self.assertEqual(response.status_code, 302)
                self.assertTrue(response.url.startswith(reverse("accounts:login")))

    def test_post_actions_reject_requests_without_a_csrf_token(self):
        material = StudyMaterial.objects.create(name="Notes", drive_url=DRIVE_URL)
        csrf_client = Client(enforce_csrf_checks=True)
        csrf_client.force_login(self.user)
        payload = {"name": "Changed", "drive_url": DOCS_URL}

        for url in (
            self.add_url,
            reverse("studymaterials:update", args=[material.pk]),
            reverse("studymaterials:delete", args=[material.pk]),
        ):
            with self.subTest(url=url):
                response = csrf_client.post(url, payload)

                self.assertEqual(response.status_code, 403)

        material.refresh_from_db()
        self.assertEqual(material.name, "Notes")
        self.assertEqual(StudyMaterial.objects.count(), 1)

    # ------------------------------------------------------------------
    # Page rendering
    # ------------------------------------------------------------------

    def test_home_renders_heading_add_button_and_empty_state(self):
        response = self.client.get(self.home_url)

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "studymaterials/home.html")
        self.assertContains(
            response,
            '<h1 class="topbar__title">Study Materials</h1>',
            html=False,
        )
        self.assertContains(response, "Add Material")
        self.assertContains(response, f'href="{self.add_url}"', html=False)
        self.assertContains(response, "No study materials yet")

    def test_card_shows_the_name_not_the_raw_url_and_opens_a_new_tab(self):
        StudyMaterial.objects.create(name="Signals notes", drive_url=DRIVE_URL)

        response = self.client.get(self.home_url)
        text = visible_text(response)

        self.assertContains(response, "Signals notes")
        self.assertNotIn(DRIVE_URL, text)
        self.assertContains(response, f'href="{DRIVE_URL}"', html=False)
        self.assertContains(response, 'target="_blank"', html=False)
        self.assertContains(response, 'rel="noopener noreferrer"', html=False)
        self.assertContains(response, 'aria-label="Edit Signals notes"', html=False)
        self.assertContains(response, 'aria-label="Delete Signals notes"', html=False)

    def test_saved_materials_are_listed_as_coloured_cards(self):
        for index in range(4):
            self.post_material(
                name=f"Material {index}",
                drive_url=f"https://drive.google.com/file/d/1Token{index}/view",
            )

        response = self.client.get(self.home_url)

        self.assertEqual(StudyMaterial.objects.count(), 4)
        self.assertEqual(response.status_code, 200)
        for index in range(4):
            with self.subTest(index=index):
                self.assertContains(response, f"Material {index}")
                self.assertContains(response, "material-card--")
        colors = set(StudyMaterial.objects.values_list("color", flat=True))
        self.assertEqual(len(colors), 4)
        self.assertTrue(colors.issubset(set(CARD_COLORS)))

    def test_unknown_material_pages_return_404(self):
        missing = 999_999
        for name in ("studymaterials:update", "studymaterials:delete"):
            with self.subTest(name=name):
                response = self.client.get(reverse(name, args=[missing]))

                self.assertEqual(response.status_code, 404)

    # ------------------------------------------------------------------
    # Add, edit and delete
    # ------------------------------------------------------------------

    def test_add_material_creates_a_card_and_redirects_home(self):
        response = self.post_material(name="  Analog notes  ", drive_url=f"  {DRIVE_URL}  ")

        self.assertRedirects(response, self.home_url, fetch_redirect_response=False)
        material = StudyMaterial.objects.get()
        self.assertEqual(material.name, "Analog notes")
        self.assertEqual(material.drive_url, DRIVE_URL)
        self.assertEqual(material.color, CARD_COLORS[0])
        page = self.client.get(self.home_url)
        self.assertContains(page, "Added “Analog notes” to your materials.")

    def test_add_material_rejects_a_non_drive_url(self):
        response = self.post_material(drive_url="https://example.com/notes.pdf")

        self.assertEqual(response.status_code, 200)
        self.assertFalse(StudyMaterial.objects.exists())
        self.assertContains(response, "drive.google.com or docs.google.com")

    def test_add_material_rejects_plain_http(self):
        response = self.post_material(
            drive_url="http://drive.google.com/file/d/abc/view"
        )

        self.assertEqual(response.status_code, 200)
        self.assertFalse(StudyMaterial.objects.exists())
        self.assertContains(response, "must start with https://")

    def test_add_material_requires_a_name(self):
        response = self.post_material(name="")

        self.assertEqual(response.status_code, 200)
        self.assertFalse(StudyMaterial.objects.exists())
        self.assertContains(response, "Enter a name for the card.")

    def test_edit_material_updates_the_name_and_link(self):
        material = StudyMaterial.objects.create(name="Old name", drive_url=DRIVE_URL)
        edit_url = reverse("studymaterials:update", args=[material.pk])

        response = self.client.get(edit_url)
        self.assertContains(response, "Old name")
        self.assertContains(response, "Google Drive link")

        response = self.client.post(edit_url, {"name": "New name", "drive_url": DOCS_URL})

        self.assertRedirects(response, self.home_url)
        material.refresh_from_db()
        self.assertEqual(material.name, "New name")
        self.assertEqual(material.drive_url, DOCS_URL)
        page = self.client.get(self.home_url)
        self.assertContains(page, "New name")
        self.assertNotIn("Old name", visible_text(page))

    def test_edit_material_rejects_an_invalid_link_without_changing_it(self):
        material = StudyMaterial.objects.create(name="Keep me", drive_url=DRIVE_URL)
        edit_url = reverse("studymaterials:update", args=[material.pk])

        response = self.client.post(
            edit_url, {"name": "Changed", "drive_url": "https://example.com/x"}
        )

        self.assertEqual(response.status_code, 200)
        material.refresh_from_db()
        self.assertEqual(material.name, "Keep me")
        self.assertEqual(material.drive_url, DRIVE_URL)

    def test_delete_requires_confirmation_and_removes_only_the_card(self):
        material = StudyMaterial.objects.create(name="Temporary", drive_url=DRIVE_URL)
        delete_url = reverse("studymaterials:delete", args=[material.pk])

        response = self.client.get(delete_url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "The file or folder itself stays in Google Drive.")
        self.assertNotIn(DRIVE_URL, visible_text(response))
        self.assertTrue(StudyMaterial.objects.filter(pk=material.pk).exists())

        response = self.client.post(delete_url)

        self.assertRedirects(response, self.home_url, fetch_redirect_response=False)
        self.assertFalse(StudyMaterial.objects.filter(pk=material.pk).exists())
        page = self.client.get(self.home_url)
        self.assertContains(page, "The file in Google Drive was not deleted.")

    def test_material_survives_logout_and_a_new_login(self):
        self.post_material(name="Persistent card")

        self.client.logout()
        self.client.force_login(self.user)
        response = self.client.get(self.home_url)

        self.assertContains(response, "Persistent card")
        self.assertTrue(StudyMaterial.objects.filter(name="Persistent card").exists())
