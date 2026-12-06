"""Views for database backup, restore and data export."""

from __future__ import annotations

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import FileResponse, Http404, HttpResponse
from django.shortcuts import redirect, render
from django.views.decorators.http import require_POST

from .services import (
    BackupError,
    backup_database,
    delete_backup,
    export_data,
    list_backups,
    resolve_backup,
    restore_database,
)

#: The exact phrase a user must type before a restore is accepted.
RESTORE_PHRASE = "RESTORE"


@login_required
def backup_list(request):
    """Show every backup with the create, download, restore and delete actions."""

    return render(
        request,
        "backup/list.html",
        {
            "backups": list_backups(),
            "restore_phrase": RESTORE_PHRASE,
        },
    )


@login_required
@require_POST
def backup_create(request):
    """Take a fresh snapshot of the live database."""

    try:
        row = backup_database()
    except BackupError as exc:
        messages.error(request, str(exc))
    else:
        messages.success(
            request, f"Backup created: {row['name']} ({row['size_label']})."
        )
    return redirect("backup:list")


@login_required
def backup_download(request, name: str):
    """Download a backup file."""

    try:
        path = resolve_backup(name)
    except BackupError:
        raise Http404("No such backup")
    return FileResponse(
        open(path, "rb"),
        as_attachment=True,
        filename=path.name,
        content_type="application/x-sqlite3",
    )


@login_required
def backup_delete(request, name: str):
    """Delete a backup after an explicit confirmation."""

    try:
        path = resolve_backup(name)
    except BackupError:
        raise Http404("No such backup")

    if request.method == "POST":
        try:
            delete_backup(name)
        except BackupError as exc:
            messages.error(request, str(exc))
        else:
            messages.success(request, f"Deleted backup {name}.")
        return redirect("backup:list")

    return render(
        request,
        "backup/confirm_delete.html",
        {"name": name, "size_label": _size_label(path)},
    )


@login_required
def backup_restore(request, name: str):
    """Restore a backup after typed confirmation and an acknowledgement."""

    try:
        path = resolve_backup(name)
    except BackupError:
        raise Http404("No such backup")

    if request.method == "POST":
        phrase = (request.POST.get("confirm_phrase") or "").strip()
        acknowledged = request.POST.get("confirm_acknowledge") == "on"

        if phrase != RESTORE_PHRASE or not acknowledged:
            messages.error(
                request,
                "Restore cancelled. Type the confirmation phrase and tick the "
                "acknowledgement box.",
            )
            return redirect("backup:restore", name=name)

        try:
            result = restore_database(name)
        except BackupError as exc:
            messages.error(request, str(exc))
        else:
            note = " A safety backup was saved first."
            if result.get("restart_recommended"):
                note += " Restart the server to reconnect cleanly."
            messages.success(request, f"Restored {name}.{note}")
        return redirect("backup:list")

    return render(
        request,
        "backup/confirm_restore.html",
        {
            "name": name,
            "size_label": _size_label(path),
            "restore_phrase": RESTORE_PHRASE,
        },
    )


@login_required
def export(request):
    """Download the whole database as portable JSON."""

    text, filename = export_data()
    response = HttpResponse(text, content_type="application/json")
    response["Content-Disposition"] = f'attachment; filename="{filename}"'
    return response


def _size_label(path) -> str:
    from .services import _human_size

    return _human_size(path.stat().st_size)
