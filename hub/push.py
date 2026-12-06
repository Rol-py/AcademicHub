"""Web Push transport for system notifications."""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass

from django.conf import settings

logger = logging.getLogger("hub.push")


@dataclass(frozen=True)
class PushResult:
    ok: bool
    status: int | None = None
    error: str = ""
    expired: bool = False


def vapid_public_key() -> str:
    return (getattr(settings, "PUSH_VAPID_PUBLIC_KEY", "") or "").strip()


def vapid_private_key() -> str:
    return (getattr(settings, "PUSH_VAPID_PRIVATE_KEY", "") or "").strip()


def vapid_configured() -> bool:
    return bool(vapid_public_key() and vapid_private_key())


def send_web_push(subscription_info: dict, payload: dict, ttl: int | None = None) -> PushResult:
    """Send one push message and never raise to the caller."""

    if not vapid_configured():
        return PushResult(ok=False, error="Push is not configured on this server.")

    try:
        from pywebpush import WebPushException, webpush
    except ImportError:  # pragma: no cover - dependency is installed in production
        return PushResult(ok=False, error="The push dependency is not installed.")

    subject = (getattr(settings, "PUSH_VAPID_SUBJECT", "") or "").strip()
    if not subject:
        subject = "mailto:admin@example.com"

    try:
        response = webpush(
            subscription_info=subscription_info,
            data=json.dumps(payload),
            vapid_private_key=vapid_private_key(),
            vapid_claims={"sub": subject},
            ttl=ttl if ttl is not None else int(getattr(settings, "NOTIFICATION_PUSH_TTL", 3600)),
            timeout=float(getattr(settings, "NOTIFICATION_PUSH_TIMEOUT", 10)),
        )
    except WebPushException as exc:
        status = getattr(getattr(exc, "response", None), "status_code", None)
        message = str(exc)[:300]
        logger.warning("Push delivery failed (status=%s): %s", status, message)
        return PushResult(
            ok=False,
            status=status,
            error=message,
            expired=status in (404, 410),
        )
    except Exception as exc:  # noqa: BLE001 - network and crypto issues both land here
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
