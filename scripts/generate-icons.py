#!/usr/bin/env python3
"""Generate RouterReclaim .icns and .ico application icons from geometric SDF shapes."""

from __future__ import annotations

import math
import shutil
import struct
import subprocess
import tempfile
import zlib
from pathlib import Path

SLATE_BG = (0x1F, 0x29, 0x37)
ACCENT_BLUE = (0x00, 0x66, 0xCC)
WHITE = (0xFF, 0xFF, 0xFF)


def _clamp(value: float, lo: float = 0.0, hi: float = 1.0) -> float:
    return max(lo, min(value, hi))


def _blend(
    dst: tuple[int, int, int, int],
    src_rgb: tuple[int, int, int],
    cov: float,
) -> tuple[int, int, int, int]:
    """Composite opaque `src_rgb` with coverage `cov` over `dst` RGBA."""
    if cov <= 0.0:
        return dst
    if cov >= 1.0:
        return (*src_rgb, 255)
    dr, dg, db, da = dst
    sr, sg, sb = src_rgb
    inv = 1.0 - cov
    if da == 0:
        return (sr, sg, sb, round(cov * 255.0))
    da_f = da / 255.0
    out_a = cov + da_f * inv
    if out_a <= 0.0:
        return (0, 0, 0, 0)
    r = round((sr * cov + dr * da_f * inv) / out_a)
    g = round((sg * cov + dg * da_f * inv) / out_a)
    b = round((sb * cov + db * da_f * inv) / out_a)
    return (r, g, b, round(out_a * 255.0))


def _sd_rounded_box(
    px: float,
    py: float,
    cx: float,
    cy: float,
    half_w: float,
    half_h: float,
    radius: float,
) -> float:
    dx = abs(px - cx) - (half_w - radius)
    dy = abs(py - cy) - (half_h - radius)
    ox = max(0.0, dx)
    oy = max(0.0, dy)
    inside = min(max(dx, dy), 0.0)
    return math.hypot(ox, oy) + inside - radius


def _dist_point_to_segment(
    px: float,
    py: float,
    ax: float,
    ay: float,
    bx: float,
    by: float,
) -> float:
    vx = bx - ax
    vy = by - ay
    denom = vx * vx + vy * vy
    if denom <= 0.0:
        return math.hypot(px - ax, py - ay)
    t = _clamp(((px - ax) * vx + (py - ay) * vy) / denom)
    return math.hypot(px - (ax + t * vx), py - (ay + t * vy))


def _build_half_shield_segments() -> list[tuple[float, float, float, float]]:
    """Sample the symmetric right half of the shield path into line segments."""
    pts: list[tuple[float, float]] = [(256.0, 108.0), (380.0, 154.0), (380.0, 258.0)]
    p0 = (380.0, 258.0)
    p1 = (380.0, 336.0)
    p2 = (326.0, 388.0)
    p3 = (256.0, 414.0)
    steps = 24
    for i in range(1, steps + 1):
        t = i / steps
        mt = 1.0 - t
        bx = (mt**3) * p0[0] + 3 * (mt**2) * t * p1[0] + 3 * mt * (t**2) * p2[0] + (t**3) * p3[0]
        by = (mt**3) * p0[1] + 3 * (mt**2) * t * p1[1] + 3 * mt * (t**2) * p2[1] + (t**3) * p3[1]
        pts.append((bx, by))
    return [(pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1]) for i in range(len(pts) - 1)]


_SHIELD_SEGMENTS = _build_half_shield_segments()


def _sd_shield(px: float, py: float) -> float:
    """Exact signed distance (in 512x512 space) to the symmetric RouterReclaim shield."""
    ux = 256.0 + abs(px - 256.0)
    min_d = min(
        _dist_point_to_segment(ux, py, ax, ay, bx, by) for ax, ay, bx, by in _SHIELD_SEGMENTS
    )
    # Determine inside vs outside using horizontal boundary crossings on monotonic segments
    inside = False
    for ax, ay, bx, by in _SHIELD_SEGMENTS:
        if (ay <= py < by) or (by <= py < ay):
            x_cross = ax + (py - ay) * (bx - ax) / (by - ay)
            if ux < x_cross:
                inside = not inside
    return -min_d if inside else min_d


def _sd_padlock(px: float, py: float) -> float:
    """Signed distance to the padlock silhouette (shackle + body) in 512x512 space."""
    ux = 256.0 + abs(px - 256.0)
    d_leg = _dist_point_to_segment(ux, py, 290.0, 220.0, 290.0, 246.0) - 9.0
    if py <= 220.0:
        d_arc = abs(math.hypot(ux - 256.0, py - 220.0) - 34.0) - 9.0
    else:
        d_arc = min(
            math.hypot(ux - 290.0, py - 220.0),
            math.hypot(ux - 222.0, py - 220.0),
        ) - 9.0
    d_shackle = min(d_leg, d_arc)
    d_body = _sd_rounded_box(px, py, 256.0, 284.0, 52.0, 42.0, 16.0)
    return min(d_shackle, d_body)


def _sd_keyhole(px: float, py: float) -> float:
    d_circle = math.hypot(px - 256.0, py - 276.0) - 10.0
    d_slot = _sd_rounded_box(px, py, 256.0, 293.0, 6.0, 11.0, 5.0)
    return min(d_circle, d_slot)


def _cov(sd_512: float, scale: float) -> float:
    """Convert 512-space signed distance into [0, 1] pixel coverage."""
    return _clamp(0.5 - sd_512 * scale)


def render_icon_rgba(size: int) -> bytes:
    """Render an anti-aliased RGBA pixel buffer for the given square icon dimension."""
    scale = size / 512.0
    inv_scale = 512.0 / size
    buf = bytearray(size * size * 4)

    for y in range(size):
        py = (y + 0.5) * inv_scale
        row_offset = y * size * 4
        in_shield_y = 104.0 <= py <= 418.0
        in_lock_y = 172.0 <= py <= 332.0
        in_key_y = 262.0 <= py <= 308.0

        for x in range(size):
            px = (x + 0.5) * inv_scale

            # Fast outside check for outer squircle
            d_bg = _sd_rounded_box(px, py, 256.0, 256.0, 232.0, 232.0, 108.0)
            cov_bg = _cov(d_bg, scale)
            if cov_bg <= 0.0:
                continue

            pixel = _blend((0, 0, 0, 0), SLATE_BG, cov_bg)

            # Inner accent ring
            d_ring = abs(_sd_rounded_box(px, py, 256.0, 256.0, 212.0, 212.0, 90.0)) - 7.0
            cov_ring = _cov(d_ring, scale)
            if cov_ring > 0.0:
                pixel = _blend(pixel, ACCENT_BLUE, cov_ring)

            # White shield
            if in_shield_y and 128.0 <= px <= 384.0:
                cov_shield = _cov(_sd_shield(px, py), scale)
                if cov_shield > 0.0:
                    pixel = _blend(pixel, WHITE, cov_shield)

            # Blue padlock
            if in_lock_y and 198.0 <= px <= 314.0:
                cov_lock = _cov(_sd_padlock(px, py), scale)
                if cov_lock > 0.0:
                    pixel = _blend(pixel, ACCENT_BLUE, cov_lock)

            # White keyhole
            if in_key_y and 242.0 <= px <= 270.0:
                cov_key = _cov(_sd_keyhole(px, py), scale)
                if cov_key > 0.0:
                    pixel = _blend(pixel, WHITE, cov_key)

            idx = row_offset + x * 4
            buf[idx : idx + 4] = bytes(pixel)

    return bytes(buf)


def encode_png(width: int, height: int, rgba: bytes) -> bytes:
    """Encode raw RGBA bytes into a valid PNG image."""

    def chunk(tag: bytes, payload: bytes) -> bytes:
        crc = zlib.crc32(tag + payload) & 0xFFFFFFFF
        return struct.pack(">I", len(payload)) + tag + payload + struct.pack(">I", crc)

    stride = width * 4
    raw = bytearray()
    for y in range(height):
        raw.append(0)
        start = y * stride
        raw.extend(rgba[start : start + stride])

    ihdr = struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)
    idat = zlib.compress(bytes(raw), level=9)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", idat) + chunk(b"IEND", b"")


def write_ico(png_by_size: dict[int, bytes], output_path: Path) -> None:
    """Write a multi-resolution PNG-in-ICO file for Windows."""
    sizes = sorted(png_by_size)
    header = struct.pack("<HHH", 0, 1, len(sizes))
    offset = 6 + 16 * len(sizes)
    directory = bytearray()
    blobs = bytearray()

    for size in sizes:
        blob = png_by_size[size]
        dim = 0 if size >= 256 else size
        directory.extend(struct.pack("<BBBBHHII", dim, dim, 0, 0, 1, 32, len(blob), offset))
        blobs.extend(blob)
        offset += len(blob)

    output_path.write_bytes(header + bytes(directory) + bytes(blobs))


def write_icns_container(png_by_size: dict[int, bytes], output_path: Path) -> None:
    """Write a standard Apple ICNS container with PNG icon chunks."""
    type_map: list[tuple[bytes, int]] = [
        (b"icp4", 16),
        (b"icp5", 32),
        (b"icp6", 64),
        (b"ic07", 128),
        (b"ic08", 256),
        (b"ic09", 512),
        (b"ic10", 1024),
        (b"ic11", 32),
        (b"ic12", 64),
        (b"ic13", 256),
        (b"ic14", 512),
    ]
    chunks = bytearray()
    for tag, size in type_map:
        blob = png_by_size[size]
        chunks.extend(tag + struct.pack(">I", 8 + len(blob)) + blob)

    total_len = 8 + len(chunks)
    output_path.write_bytes(b"icns" + struct.pack(">I", total_len) + bytes(chunks))


def write_icns(png_by_size: dict[int, bytes], output_path: Path) -> None:
    """Generate a macOS .icns using `iconutil` when available, else pure-Python container."""
    iconutil = shutil.which("iconutil")
    if not iconutil:
        write_icns_container(png_by_size, output_path)
        return

    iconset_entries = [
        ("icon_16x16.png", 16),
        ("icon_16x16@2x.png", 32),
        ("icon_32x32.png", 32),
        ("icon_32x32@2x.png", 64),
        ("icon_128x128.png", 128),
        ("icon_128x128@2x.png", 256),
        ("icon_256x256.png", 256),
        ("icon_256x256@2x.png", 512),
        ("icon_512x512.png", 512),
        ("icon_512x512@2x.png", 1024),
    ]
    with tempfile.TemporaryDirectory() as tmp:
        iconset_dir = Path(tmp) / "RouterReclaim.iconset"
        iconset_dir.mkdir(parents=True, exist_ok=True)
        for filename, size in iconset_entries:
            (iconset_dir / filename).write_bytes(png_by_size[size])
        proc = subprocess.run(
            [iconutil, "-c", "icns", str(iconset_dir), "-o", str(output_path)],
            capture_output=True,
            text=True,
            check=False,
        )
        if proc.returncode != 0:
            write_icns_container(png_by_size, output_path)


def main() -> int:
    repo_root = Path(__file__).resolve().parents[1]
    icons_dir = repo_root / "packaging" / "icons"
    icons_dir.mkdir(parents=True, exist_ok=True)

    required_sizes = (16, 32, 48, 64, 128, 256, 512, 1024)
    png_by_size = {
        size: encode_png(size, size, render_icon_rgba(size)) for size in required_sizes
    }

    icns_path = icons_dir / "RouterReclaim.icns"
    ico_path = icons_dir / "RouterReclaim.ico"

    write_icns(png_by_size, icns_path)
    write_ico({s: png_by_size[s] for s in (16, 32, 48, 64, 128, 256)}, ico_path)

    print(f"Generated {icns_path} ({icns_path.stat().st_size} bytes)")
    print(f"Generated {ico_path} ({ico_path.stat().st_size} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
