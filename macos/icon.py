"""The Mac app's icon: the web app's favicon (web/favicon.svg), drawn large on a Mac-style
rounded tile with a soft shadow.

Shapes are drawn from their signed distances, which gives smooth edges without
supersampling, and only numpy is needed.
"""
from __future__ import annotations

import struct
import zlib
from pathlib import Path

import numpy as np

# colours from web/favicon.svg
CREAM = (0xF2, 0xEE, 0xE3)
PARK = (0xC9, 0xE3, 0xB2)
WATER = (0xA6, 0xD0, 0xEF)
WHITE = (0xFF, 0xFF, 0xFF)
ASPHALT = (0x3A, 0x40, 0x48)
CENTRE_LINE = (0xFF, 0xD3, 0x4D)

# Apple's icon grid: an 824-pixel tile in the middle of 1024, with room for its shadow.
TILE = 824 / 1024
SHADOW_OFFSET = 10 / 1024
SHADOW_BLUR = 20 / 1024
SHADOW_ALPHA = 0.3
RIM = 4 / 1024  # a faint darker edge, like the favicon's

# iconutil's file names, and their sizes in pixels
ICONSET = {
    "icon_16x16.png": 16, "icon_16x16@2x.png": 32,
    "icon_32x32.png": 32, "icon_32x32@2x.png": 64,
    "icon_128x128.png": 128, "icon_128x128@2x.png": 256,
    "icon_256x256.png": 256, "icon_256x256@2x.png": 512,
    "icon_512x512.png": 512, "icon_512x512@2x.png": 1024,
}


def _cubic(p0, p1, p2, p3, n: int = 40) -> np.ndarray:
    t = np.linspace(0, 1, n)[:, None]
    p0, p1, p2, p3 = (np.array(p, float) for p in (p0, p1, p2, p3))
    return (1 - t) ** 3 * p0 + 3 * (1 - t) ** 2 * t * p1 + 3 * (1 - t) * t ** 2 * p2 + t ** 3 * p3


def _path(*pieces) -> np.ndarray:
    """Points and curves joined into one polyline."""
    out = []
    for piece in pieces:
        piece = np.atleast_2d(np.array(piece, float))
        if out and np.allclose(out[-1][-1], piece[0]):
            piece = piece[1:]
        out.append(piece)
    return np.vstack(out)


# The favicon's shapes, in its 64-unit coordinates (its SVG paths, with smooth curves expanded).
# One change: the short street on the right runs down to the cross street, where the favicon
# stops it beside the road, which looks like a mistake at this size.
PARK_OUTLINE = _path([0, 0], [28, 0], _cubic((28, 0), (29, 9), (23, 15), (15, 16.5)),
                     _cubic((15, 16.5), (7, 18), (0, 23), (0, 23)))
WATER_OUTLINE = _path(_cubic((64, 35), (55, 37.5), (47.5, 43.5), (45.5, 52.5)),
                      _cubic((45.5, 52.5), (44.7, 56.3), (44.6, 60), (45, 64)), [64, 64])
STREETS = [((0, 34.5), (64, 34.5)), ((34, 0), (34, 64)), ((0, 51), (33, 51)), ((49, 0), (49, 34.5))]
ROAD = _path(_cubic((7, 72), (11, 53), (25, 51), (30, 39.5)),
             _cubic((30, 39.5), (35, 28), (41, 17), (59, -8)))


def _polyline(x, y, pts):
    """Distance from points (x, y) to the polyline `pts`, and how far along it the nearest point is."""
    best = np.full(x.shape, np.inf)
    along = np.zeros(x.shape)
    start = 0.0
    for (ax, ay), (bx, by) in zip(pts[:-1], pts[1:]):
        dx, dy = bx - ax, by - ay
        length = float(np.hypot(dx, dy))
        if length == 0:
            continue
        t = np.clip(((x - ax) * dx + (y - ay) * dy) / length ** 2, 0, 1)
        d2 = (x - ax - t * dx) ** 2 + (y - ay - t * dy) ** 2
        closer = d2 < best
        best = np.where(closer, d2, best)
        along = np.where(closer, start + t * length, along)
        start += length
    return np.sqrt(best), along


def _polygon(x, y, pts):
    """Signed distance to the closed outline `pts`: negative inside."""
    closed = np.vstack([pts, pts[:1]])
    dist, _ = _polyline(x, y, closed)
    inside = np.zeros(x.shape, bool)
    with np.errstate(divide="ignore", invalid="ignore"):
        for (ax, ay), (bx, by) in zip(closed[:-1], closed[1:]):
            inside ^= ((ay > y) != (by > y)) & (x < ax + (y - ay) * (bx - ax) / (by - ay))
    return np.where(inside, -dist, dist)


def _stroke(x, y, a, b, width):
    """Signed distance to a straight line from a to b, `width` wide, with flat ends."""
    (ax, ay), (bx, by) = a, b
    length = float(np.hypot(bx - ax, by - ay))
    ux, uy = (bx - ax) / length, (by - ay) / length
    along = np.abs((x - ax) * ux + (y - ay) * uy - length / 2) - length / 2
    across = np.abs((y - ay) * ux - (x - ax) * uy) - width / 2
    return np.hypot(np.maximum(along, 0), np.maximum(across, 0)) + np.minimum(np.maximum(along, across), 0)


def _squircle(x, y, cx, cy, half, n: float = 5.0):
    """Roughly the signed distance to a superellipse, the shape of a Mac app icon."""
    return ((np.abs((x - cx) / half) ** n + np.abs((y - cy) / half) ** n) ** (1 / n) - 1) * half


def _cover(d):
    """Signed distance in pixels to how much of each pixel a shape covers, smooth over one pixel."""
    return np.clip(0.5 - d, 0, 1)


def render(size: int = 1024) -> np.ndarray:
    """The icon as a size × size RGBA image (uint8)."""
    centres = np.arange(size) + 0.5
    x, y = np.meshgrid(centres, centres)
    half = size * TILE / 2
    mid = size / 2
    unit = 2 * half / 64  # pixels per favicon unit
    u, v = (x - mid + half) / unit, (y - mid + half) / unit

    colour = np.empty((size, size, 3))
    colour[:] = CREAM

    def paint(distance, rgb):  # distance in favicon units
        cover = _cover(distance * unit)[..., None]
        colour[:] = colour * (1 - cover) + np.array(rgb, float) * cover

    paint(_polygon(u, v, PARK_OUTLINE), PARK)
    paint(_polygon(u, v, WATER_OUTLINE), WATER)
    paint(np.min([_stroke(u, v, a, b, 3.4) for a, b in STREETS], axis=0), WHITE)
    road, along = _polyline(u, v, ROAD)
    paint(road - 9.5, WHITE)
    paint(road - 7.5, ASPHALT)
    phase = along % 10  # dashes 5.5 long, gaps 4.5
    dash = np.where(phase < 5.5, np.maximum(-phase, phase - 5.5), np.minimum(phase - 5.5, 10 - phase))
    paint(np.maximum(road - 1.2, dash), CENTRE_LINE)

    tile = _squircle(x, y, mid, mid, half)
    rim = np.clip(_cover(tile) - _cover(tile + size * RIM), 0, 1)
    colour *= 1 - 0.1 * rim[..., None]
    tile_alpha = _cover(tile)
    blur = size * SHADOW_BLUR
    t = np.clip((blur - _squircle(x, y, mid, mid + size * SHADOW_OFFSET, half)) / (2 * blur), 0, 1)
    shadow_alpha = SHADOW_ALPHA * t * t * (3 - 2 * t)

    alpha = tile_alpha + shadow_alpha * (1 - tile_alpha)  # the tile over its (black) shadow
    with np.errstate(divide="ignore", invalid="ignore"):
        rgb = np.where(alpha[..., None] > 0, colour * (tile_alpha / alpha)[..., None], 0)
    return np.dstack([rgb, alpha * 255]).round().clip(0, 255).astype(np.uint8)


def shrink(image: np.ndarray, size: int) -> np.ndarray:
    """`image` scaled down to size × size by averaging blocks of pixels; size must divide its own."""
    factor = image.shape[0] // size
    rgba = image.astype(float) / 255
    rgba[..., :3] *= rgba[..., 3:]  # average with premultiplied alpha
    rgba = rgba.reshape(size, factor, size, factor, 4).mean(axis=(1, 3))
    with np.errstate(divide="ignore", invalid="ignore"):
        rgba[..., :3] = np.where(rgba[..., 3:] > 0, rgba[..., :3] / rgba[..., 3:], 0)
    return (rgba * 255).round().clip(0, 255).astype(np.uint8)


def write_png(path, image: np.ndarray) -> None:
    """Save an RGBA uint8 image as a PNG."""
    height, width, _ = image.shape
    rows = np.hstack([np.zeros((height, 1), np.uint8), image.reshape(height, width * 4)])

    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))

    Path(path).write_bytes(b"\x89PNG\r\n\x1a\n"
                           + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0))
                           + chunk(b"IDAT", zlib.compress(rows.tobytes(), 9))
                           + chunk(b"IEND", b""))


def write_iconset(folder) -> None:
    """The PNGs that `iconutil -c icns` turns into an .icns file."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    full = render(1024)
    for name, size in ICONSET.items():
        write_png(folder / name, full if size == 1024 else shrink(full, size))
