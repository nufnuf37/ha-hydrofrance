"""Draw the HydroFrance brand images (#259) with the standard library only.

A blue water drop crossed by two white waves, on a transparent background,
trimmed to the drop. Original work, under the repository licence. Run from the
repository root:

    python scripts/make_brand_icons.py

It writes ``icon.png`` (256 px), ``icon@2x.png`` (512 px) and the same images as
``logo.png`` / ``logo@2x.png`` into ``custom_components/hydrofrance/brand/``.
Running it twice gives identical files with the same Python and zlib (checked
with CPython 3.12); other versions may compress to different bytes.
"""
from __future__ import annotations

import math
import struct
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BRAND = ROOT / "custom_components" / "hydrofrance" / "brand"
SUPERSAMPLE = 4
TOP = (0x4F, 0xC3, 0xF7)     # light blue
BOTTOM = (0x01, 0x57, 0x9B)  # deep blue
WHITE = (0xFF, 0xFF, 0xFF)

# Drop geometry in unit coordinates (0..1, y downwards): circle + tangent cone to the tip.
CX, CY, R = 0.5, 0.60, 0.40
_D = CY  # distance from the tip (0.5, 0) to the circle centre
_SIN = R / _D
_TAN = _SIN / math.sqrt(1 - _SIN * _SIN)
_Y_TANGENT = math.sqrt(_D * _D - R * R) * math.sqrt(1 - _SIN * _SIN)


def _in_drop(x: float, y: float) -> bool:
    if (x - CX) ** 2 + (y - CY) ** 2 <= R * R:
        return True
    return 0.0 <= y <= _Y_TANGENT and abs(x - CX) <= y * _TAN


def _wave(x: float, base: float, amplitude: float = 0.035) -> float:
    return base + amplitude * math.sin(2 * math.pi * (x - CX) * 1.6)


def _colour(x: float, y: float) -> tuple[int, int, int, int]:
    if not _in_drop(x, y):
        return (0, 0, 0, 0)
    # Two white wave bands across the lower half of the drop.
    for base, thickness in ((0.57, 0.075), (0.74, 0.065)):
        if _wave(x, base) <= y <= _wave(x, base) + thickness:
            return (*WHITE, 255)
    t = min(1.0, max(0.0, y))
    rgb = tuple(round(a + (b - a) * t) for a, b in zip(TOP, BOTTOM, strict=True))
    return (rgb[0], rgb[1], rgb[2], 255)


def render(size: int) -> bytes:
    """RGBA rows of a ``size`` x ``size`` image, anti-aliased by supersampling."""
    n = SUPERSAMPLE
    rows = bytearray()
    for py in range(size):
        rows.append(0)  # PNG filter type: none
        for px in range(size):
            acc = [0, 0, 0, 0]
            for sy in range(n):
                y = (py + (sy + 0.5) / n) / size
                for sx in range(n):
                    x = (px + (sx + 0.5) / n) / size
                    r, g, b, a = _colour(x, y)
                    acc[0] += r * a
                    acc[1] += g * a
                    acc[2] += b * a
                    acc[3] += a
            alpha = acc[3]
            if alpha:
                rows += bytes((round(acc[0] / alpha), round(acc[1] / alpha),
                               round(acc[2] / alpha), round(alpha / (n * n))))
            else:
                rows += b"\x00\x00\x00\x00"
    return bytes(rows)


def png(size: int, rows: bytes) -> bytes:
    def chunk(kind: bytes, data: bytes) -> bytes:
        return (struct.pack(">I", len(data)) + kind + data
                + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF))

    header = struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0)  # 8-bit RGBA
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header)
            + chunk(b"IDAT", zlib.compress(rows, 9)) + chunk(b"IEND", b""))


def main() -> None:
    BRAND.mkdir(parents=True, exist_ok=True)
    for size, suffix in ((256, ""), (512, "@2x")):
        data = png(size, render(size))
        for name in ("icon", "logo"):
            (BRAND / f"{name}{suffix}.png").write_bytes(data)
            print(f"{name}{suffix}.png", size, len(data), "bytes")


if __name__ == "__main__":
    main()
