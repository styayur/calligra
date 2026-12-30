"""Bounded display pixels for the API and local Companion.

The reader is selected before decoding. Never pass arbitrary uploads to a
format probe that could start a document, SVG or external process loader.
"""
from __future__ import annotations

import struct
from typing import Iterable

import numpy as np
import pyvips as vips

MAX_ASSET_BYTES = 40 * 1024 * 1024
EXTENSIONS = {"JPEG": ".jpg", "PNG": ".png", "WEBP": ".webp", "BMP": ".bmp", "TIFF": ".tiff"}


def kind(data: bytes) -> str:
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "PNG"
    if data.startswith(b"\xff\xd8\xff"):
        return "JPEG"
    if data.startswith(b"RIFF") and data[8:12] == b"WEBP":
        return "WEBP"
    if data.startswith((b"II*\x00", b"MM\x00*", b"II+\x00", b"MM\x00+")):
        return "TIFF"
    if data.startswith(b"BM"):
        return "BMP"
    raise OSError("Unsupported raster format")


def _check_size(width, height, limit, pixels, expected):
    if min(width, height) < 1 or max(width, height) > limit or width * height > pixels:
        raise ValueError("Excessive image dimensions")
    if expected is not None and (width, height) != expected:
        raise ValueError("Image dimensions disagree with metadata")


def _check_still_png(data):
    # acTL must precede the first IDAT. Walk chunk lengths, never pixel data.
    offset = 8
    while offset + 12 <= len(data):
        length, name = struct.unpack_from(">I4s", data, offset)
        if name == b"acTL":
            raise ValueError("Expected a still PNG")
        if name == b"IDAT":
            return
        offset += length + 12
    raise ValueError("Missing PNG pixels")


def _bmp(data, limit, pixels, expected):
    # The portable libvips build has no BMP loader. Only the API imports
    # the OpenCV codec, and only after bounding the DIB header.
    if len(data) < 26:
        raise ValueError("Truncated BMP")
    header, = struct.unpack_from("<I", data, 14)
    if header == 12:
        width, height = struct.unpack_from("<HH", data, 18)
    elif header in (40, 52, 56, 64, 108, 124) and len(data) >= 14 + header:
        width, height = struct.unpack_from("<ii", data, 18)
        height = abs(height)
    else:
        raise ValueError("Unsupported bitmap header")
    _check_size(width, height, limit, pixels, expected)
    import cv2
    try:
        bitmap = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_UNCHANGED)
        if bitmap is None or bitmap.shape[:2] != (height, width):
            raise ValueError("Invalid BMP")
        code = cv2.COLOR_GRAY2RGBA if bitmap.ndim == 2 else cv2.COLOR_BGRA2RGBA
        return cv2.cvtColor(bitmap, code)
    except cv2.error as exc:
        raise ValueError("Malformed bitmap") from exc


def decode(data: bytes, formats: Iterable[str] = EXTENSIONS, *, limit=16000,
           pixels=32_000_000, expected=None, orient=False, still=False) -> np.ndarray:
    """Return a detached 8-bit RGBA frame. Coordinates are raw unless requested."""
    if len(data) > MAX_ASSET_BYTES:
        raise ValueError("Asset exceeds the 40 MB limit")
    name = kind(data)
    if name not in formats:
        raise ValueError("Unexpected raster format")
    if name == "BMP":
        return _bmp(data, limit, pixels, expected)
    if name == "PNG" and still:
        _check_still_png(data)
    try:
        load = {"PNG": vips.Image.pngload_buffer, "JPEG": vips.Image.jpegload_buffer,
                "TIFF": vips.Image.tiffload_buffer, "WEBP": vips.Image.webpload_buffer}[name]
        # Format-specific loaders read the header lazily. Validate before
        # evaluating any pixel operation, including orientation and conversion.
        frame = load(data, fail_on="truncated")
        _check_size(frame.width, frame.height, limit, pixels, expected)
        if frame.bands > 5 or frame.format in ("complex", "dpcomplex"):
            raise ValueError("Unsupported raster bands")
        if orient:
            frame = frame.autorot()
        if frame.interpretation in ("cmyk", "lab", "labs", "xyz", "rgb16"):
            frame = frame.colourspace("srgb")
        # Clamp signed TIFF data before any numerical use by the application.
        frame = frame.cast("uchar")
        if frame.bands in (1, 2):
            channel = frame[0]
            rgb = channel.bandjoin([channel, channel])
            frame = rgb if frame.bands == 1 else rgb.bandjoin(frame[1])
        if frame.bands == 3:
            frame = frame.bandjoin(255)
        if frame.bands != 4:
            raise ValueError("Unsupported raster bands")
        return frame.numpy()
    except vips.Error as exc:
        raise ValueError("Invalid raster data") from exc


def png(pixels):
    return vips.Image.new_from_array(np.ascontiguousarray(pixels, dtype=np.uint8)).pngsave_buffer(strip=True)


def gray(pixels):
    if pixels.ndim == 2:
        return pixels
    # Fixed-point luminance preserves the output of the original 8-bit path.
    out = np.multiply(pixels[..., 0], 19595, dtype=np.uint32)
    out += np.multiply(pixels[..., 1], 38470, dtype=np.uint32)
    out += np.multiply(pixels[..., 2], 7471, dtype=np.uint32)
    return ((out + 32768) >> 16).astype(np.uint8)


def bounds(mask):
    """Return exclusive right and bottom edges without allocating per-ink coordinates."""
    rows = np.flatnonzero(mask.any(axis=1))
    if not rows.size:
        return None
    cols = np.flatnonzero(mask.any(axis=0))
    return int(cols[0]), int(rows[0]), int(cols[-1]) + 1, int(rows[-1]) + 1


def ink_bounds(rgba):
    alpha = rgba[..., 3]
    return bounds(alpha if alpha.min() < 255 else gray(rgba) < 245)


def contrast(channel, cutoff):
    counts = np.bincount(channel.ravel(), minlength=256)
    lo = int(np.searchsorted(counts.cumsum(), channel.size * cutoff[0] // 100, side="right"))
    hi = 255 - int(np.searchsorted(counts[::-1].cumsum(), channel.size * cutoff[1] // 100, side="right"))
    if hi <= lo:
        return channel
    scale = 255.0 / (hi - lo)
    return np.clip(np.arange(256) * scale - lo * scale, 0, 255).astype(np.uint8)[channel]


def resize(channel, width, height, *, kernel="lanczos3"):
    """Resize a coverage mask, without a colour transform."""
    image = vips.Image.new_from_array(np.ascontiguousarray(channel))
    return image.resize(width / image.width, vscale=height / image.height, kernel=kernel).numpy()
