"""Views for the Study Materials page.

Every management action requires an authenticated user; Django's global CSRF
middleware protects each POST form. Deleting a card only deletes its database
row — the linked file in Google Drive is never touched.
"""

from __future__ import annotations

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse

from .forms import StudyMaterialForm
from .models import StudyMaterial


@login_required
def home(request):
    """Show every saved material as a card."""

    return render(
        request,
        "studymaterials/home.html",
        {"materials": StudyMaterial.objects.all()},
    )


@login_required
def material_create(request):
    form = StudyMaterialForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        material = form.save(commit=False)
        material.color = StudyMaterial.suggest_color()
        material.save()
        messages.success(request, f"Added “{material.name}” to your materials.")
        return redirect("studymaterials:home")

    return render(
        request,
        "studymaterials/form.html",
        {"form": form, "is_edit": False, "material": None},
    )


@login_required
def material_update(request, pk: int):
    material = get_object_or_404(StudyMaterial, pk=pk)
    form = StudyMaterialForm(request.POST or None, instance=material)
    if request.method == "POST" and form.is_valid():
        material = form.save()
        messages.success(request, f"Updated “{material.name}”.")
        return redirect("studymaterials:home")

    return render(
        request,
        "studymaterials/form.html",
        {"form": form, "is_edit": True, "material": material},
    )


@login_required
def material_delete(request, pk: int):
    material = get_object_or_404(StudyMaterial, pk=pk)
    if request.method == "POST":
        name = material.name
        material.delete()
        messages.success(
            request,
            f"Removed “{name}”. The file in Google Drive was not deleted.",
        )
        return redirect("studymaterials:home")

    return render(
        request,
        "studymaterials/confirm_delete.html",
        {
            "object": material,
            "title": f"Delete “{material.name}”?",
            "message": (
                "This removes the card from Academic Hub only. The file or folder "
                "itself stays in Google Drive."
            ),
            "cancel_url": reverse("studymaterials:home"),
            "cancel_label": "Keep the card",
        },
    )
