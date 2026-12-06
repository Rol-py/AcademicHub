"""Standards-based Web Push transport built on ``pywebpush``.

Everything that talks to a push service lives here so the rest of the app can
work against a tiny, testable interface. When VAPID keys are missing the module
reports that honestly instead of pretending a notification was sent.
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass

from django.conf import settings

logger = logging.getLogger("notifications.push")


@dataclass(frozen=True)
class PushResult:
    """The outcome of one delivery attempt to one device."""

    ok: bool
    status: int | None = None
    error: str = ""
    expired: bool = False


def vapid_public_key() -> str:
    return (getattr(settings, "PUSH_VAPID_PUBLIC_KEY", "") or "").strip()


def vapid_private_key() -> str:
    return (getattr(settings, "PUSH_VAPID_PRIVATE_KEY", "") or "").strip()


def vapid_configured() -> bool:
    """True when both halves of the VAPID key pair are present."""

    return bool(vapid_public_key() and vapid_private_key())


def _vapid_claims() -> dict:
    subject = (getattr(settings, "PUSH_VAPID_SUBJECT", "") or "").strip()
    if not subject:
        subject = "mailto:admin@example.com"
    return {"sub": subject}


def send_web_push(subscription_info: dict, payload: dict, ttl: int | None = None) -> PushResult:
    """Send *payload* to a single subscription and never raise.

    A 404 or 410 response means the subscription no longer exists at the push
    service; the caller is expected to deactivate it.
    """

    if not vapid_configured():
        return PushResult(ok=False, error="VAPID keys are not configured on the server.")

    try:
        from pywebpush import WebPushException, webpush
    except ImportError:  # pragma: no cover - dependency is pinned in requirements
        return PushResult(ok=False, error="pywebpush is not installed.")

    if ttl is None:
        ttl = int(getattr(settings, "NOTIFICATION_PUSH_TTL", 3600))

    try:
        response = webpush(
            subscription_info=subscription_info,
            data=json.dumps(payload),
            vapid_private_key=vapid_private_key(),
            vapid_claims=_vapid_claims(),
            ttl=ttl,
            timeout=float(getattr(settings, "NOTIFICATION_PUSH_TIMEOUT", 10)),
        )
    except WebPushException as exc:
        status = getattr(getattr(exc, "response", None), "status_code", None)
        expired = status in (404, 410)
        message = str(exc)
        if len(message) > 300:
            message = message[:300]
        logger.warning("Push delivery failed (status=%s, expired=%s): %s", status, expired, message)
        return PushResult(ok=False, status=status, error=message, expired=expired)
    except Exception as exc:  # noqa: BLE001 - network and crypto errors both land here
        message = str(exc)[:300]
        logger.warning("Push delivery error: %s", message)
        return PushResult(ok=False, error=message)

    status = getattr(response, "status_code", None)
    if status is not None and not 200 <= int(status) < 300:
        return PushResult(
            ok=False,
            status=int(status),
            error=f"Push service returned HTTP {status}.",
            expired=int(status) in (404, 410),
        )
    return PushResult(ok=True, status=int(status) if status is not None else 201)
