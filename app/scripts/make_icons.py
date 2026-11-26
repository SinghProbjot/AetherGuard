"""Genera le icone PNG della PWA (scudo + onde WiFi) senza dipendenze esterne.
Uso: python app/scripts/make_icons.py app/public
"""
import math
import struct
import sys
import zlib
from pathlib import Path

BG = (11, 15, 20)
FG = (79, 209, 197)


def shield(x: float, y: float) -> float:
    """Distanza approssimata dal bordo scudo (negativo = dentro). Coordinate 0..1."""
    cx = x - 0.5
    top, bottom = 0.16, 0.86
    if y < top or y > bottom:
        return 1.0
    t = (y - top) / (bottom - top)
    half = 0.32 if t < 0.45 else 0.32 * math.sqrt(max(0.0, 1 - ((t - 0.45) / 0.55) ** 2))
    return abs(cx) - half


def pixel(x: float, y: float) -> tuple[int, int, int]:
    s = shield(x, y)
    on = -0.035 < s < 0.0                     # contorno scudo
    dx, dy = x - 0.5, y - 0.66
    r = math.hypot(dx, dy)
    ang = math.degrees(math.atan2(-dy, dx))
    if 45 < ang < 135:                         # archi WiFi verso l'alto
        for rad in (0.13, 0.22):
            if abs(r - rad) < 0.022:
                on = True
    if r < 0.035:
        on = True
    return FG if on else BG


def png(size: int, path: Path, ss: int = 3) -> None:
    rows = bytearray()
    for j in range(size):
        rows.append(0)
        for i in range(size):
            acc = [0, 0, 0]
            for a in range(ss):
                for b in range(ss):
                    c = pixel((i + (a + .5) / ss) / size, (j + (b + .5) / ss) / size)
                    for k in range(3):
                        acc[k] += c[k]
            rows += bytes(v // (ss * ss) for v in acc)

    def chunk(t: bytes, d: bytes) -> bytes:
        return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)

    data = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", size, size, 8, 2, 0, 0, 0))
    data += chunk(b"IDAT", zlib.compress(bytes(rows), 9)) + chunk(b"IEND", b"")
    path.write_bytes(data)


if __name__ == "__main__":
    out = Path(sys.argv[1] if len(sys.argv) > 1 else "public")
    for s in (180, 192, 512):
        png(s, out / f"icon-{s}.png")
        print("ok", s)
