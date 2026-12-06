"""Generate the PNG application icons used by the web app manifest.

The project ships no image libraries, so the icons are drawn pixel by pixel and
written as PNGs with the standard library only. Re-run this command if the
branding changes:

    python manage.py generate_pwa_icons
"""

from __future__ import annotations

import math
import struct
import zlib
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand

BACKGROUND = (11, 17, 26)
BORDER = (36, 51, 73)
ACCENT_A = (139, 156, 255)
ACCENT_B = (61, 214, 196)

# The letter "A" as three strokes, in unit coordinates.
STROKES = (
    ((0.30, 0.80), (0.50, 0.22)),
    ((0.50, 0.22), (0.70, 0.80)),
    ((0.375, 0.58), (0.625, 0.58)),
)


def _chunk(tag: bytes, data: bytes) -> bytes:
    return (
        struct.pack(">I", len(data))
        + tag
        + data
        + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
    )


def _write_png(path: Path, width: int, height: int, pixels: list[bytes]) -> None:
    raw = b"".join(b"\x00" + row for row in pixels)
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)
    payload = (
        b"\x89PNG\r\n\x1a\n"
        + _chunk(b"IHDR", ihdr)
        + _chunk(b"IDAT", zlib.compress(raw, 9))
        + _chunk(b"IEND", b"")
    )
    path.write_bytes(payload)


def _distance_to_segment(px, py, a, b) -> float:
    ax, ay = a
    bx, by = b
    dx, dy = bx - ax, by - ay
    length_sq = dx * dx + dy * dy
    if length_sq == 0:
        return math.hypot(px - ax, py - ay)
    t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / length_sq))
    return math.hypot(px - (ax + t * dx), py - (ay + t * dy))


def _rounded_alpha(x, y, size, radius, inset) -> float:
    """Coverage of a rounded square at pixel centre (x, y)."""

    lo = inset
    hi = size - inset
    if x < lo or x > hi or y < lo or y > hi:
        return 0.0
    cx = min(max(x, lo + radius), hi - radius)
    cy = min(max(y, lo + radius), hi - radius)
    dist = math.hypot(x - cx, y - cy)
    if dist <= radius:
        return 1.0
    return 0.0


def _glyph_alpha(x, y, size, scale, thickness) -> float:
    """Coverage of the 'A' glyph at pixel centre (x, y)."""

    # Map to unit space with the glyph centred and scaled.
    offset = (1.0 - scale) / 2.0
    ux = (x / size - offset) / scale
    uy = (y / size - offset) / scale
    if ux < 0 or ux > 1 or uy < 0 or uy > 1:
        return 0.0
    best = min(
        _distance_to_segment(ux, uy, a, b) for a, b in STROKES
    )
    half = thickness / 2.0
    if best <= half:
        return 1.0
    return 0.0


def _blend(base, top, alpha):
    return tuple(
        int(round(base[i] * (1 - alpha) + top[i] * alpha)) for i in range(3)
    )


def _render(size, rounded=True, full_bleed=False):
    radius = size * 0.22
    inset = 0 if full_bleed else size * 0.012
    border_width = max(1.0, size * 0.018)
    glyph_scale = 0.62 if full_bleed else 0.68
    thickness = 0.085
    samples = 2
    step = 1.0 / samples

    rows = []
    for py in range(size):
        row = bytearray()
        for px in range(size):
            r = g = b = 0
            a = 0.0
            for sy in range(samples):
                for sx in range(samples):
                    x = px + (sx + 0.5) * step
                    y = py + (sy + 0.5) * step
                    cover = (
                        1.0
                        if full_bleed
                        else _rounded_alpha(x, y, size, radius, inset)
                    )
                    if cover <= 0:
                        continue
                    colour = BACKGROUND
                    if not full_bleed:
                        edge = _rounded_alpha(x, y, size, radius, inset)
                        inner = _rounded_alpha(
                            x, y, size, radius - border_width, inset + border_width
                        )
                        if edge > 0 and inner <= 0:
                            colour = BORDER
                    if _glyph_alpha(x, y, size, glyph_scale, thickness) > 0:
                        t = (x + y) / (2.0 * size)
                        accent = _blend(ACCENT_A, ACCENT_B, t)
                        colour = accent
                    r += colour[0] * cover
                    g += colour[1] * cover
                    b += colour[2] * cover
                    a += cover
            total = samples * samples
            if a <= 0:
                row += bytes((0, 0, 0, 0))
            else:
                row += bytes(
                    (
                        int(round(r / a)),
                        int(round(g / a)),
                        int(round(b / a)),
                        int(round(255 * a / total)),
                    )
                )
        rows.append(bytes(row))
    return rows


class Command(BaseCommand):
    help = "Generate the PNG icons referenced by the web app manifest."

    def handle(self, *args, **options):
        target = Path(settings.BASE_DIR) / "static" / "img"
        target.mkdir(parents=True, exist_ok=True)

        outputs = (
            ("pwa-192.png", 192, True, False),
            ("pwa-512.png", 512, True, False),
            ("pwa-maskable-512.png", 512, False, True),
            ("apple-touch-icon.png", 180, False, True),
        )
        for name, size, rounded, full_bleed in outputs:
            pixels = _render(size, rounded=rounded, full_bleed=full_bleed)
            path = target / name
            _write_png(path, size, size, pixels)
            self.stdout.write(self.style.SUCCESS(f"Wrote {path}"))
