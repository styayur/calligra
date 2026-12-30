"""Synthetic fixtures for the local glyph image trust boundary."""
from hashlib import sha256
from base64 import b64decode
from pathlib import Path
import json
import struct
import zlib
from types import SimpleNamespace

import numpy as np
import pytest
import pyvips

from app.providers.base import RawGlyphRecord
from app.services import asset_store
from app.services.embedding_service import EmbeddingService, VisualGlyphEmbedder
from app.utils import raster as pixels
from app.utils.image_meta import decode_display_raster, inspect_asset_bytes


# Freeze the 8x4 single-dot fixtures and expected RGBA bytes from the original
# Pillow 13 decoder. The signed TIFF contains one negative value (-20).
SAMPLES = {(m, k): (b64decode(raw), b64decode(ref)) for m, k, raw, ref in
           json.loads(Path(__file__).with_name("display_pixels.json").read_bytes())}


def raster(mode, kind):
    return SAMPLES[mode, kind][0]


@pytest.mark.parametrize("mode,kind", [
    ("I", "TIFF"), ("L", "TIFF"), ("L", "JPEG"), ("L", "PNG"), ("L", "BMP"), ("L", "WEBP")
])
def test_display_and_embeddings_preserve_supported_rasters(tmp_path, mode, kind):
    data = raster(mode, kind)
    reference = np.frombuffer(SAMPLES[mode, kind][1], np.uint8).reshape((4, 8, 4))
    display, extension = decode_display_raster(data)
    assert display.dtype == np.uint8
    np.testing.assert_array_equal(display, reference)
    metadata = inspect_asset_bytes(data)
    assert metadata.checksum == sha256(data).hexdigest()
    assert metadata.extension == extension
    (tmp_path / "crop").write_bytes(data)
    vector = EmbeddingService(tmp_path).embed_glyph(SimpleNamespace(asset_url="/assets/crop"))
    np.testing.assert_array_equal(vector, VisualGlyphEmbedder.embed_image(reference))


def test_unlisted_decoder_never_runs_for_disguised_glyph(tmp_path, monkeypatch):
    data = raster("L", "GIF")
    # An unlisted decoder must never get a chance to load the file.
    def unexpected(*args):
        pytest.fail("reached GIF decoder")
    monkeypatch.setattr(pyvips.Image, "new_from_buffer", unexpected)
    with pytest.raises(ValueError):
        inspect_asset_bytes(data, "crop.png")
    (tmp_path / "crop.png").write_bytes(data)
    with pytest.raises(OSError):
        EmbeddingService(tmp_path).embed_glyph(SimpleNamespace(asset_url="/assets/crop.png"))


def test_store_uses_the_bytes_it_inspected(tmp_path, monkeypatch):
    original = raster("L", "PNG")
    source = tmp_path / "crop.png"
    source.write_bytes(original)

    def inspect_then_replace(data, name):
        metadata = inspect_asset_bytes(data, name)
        source.write_bytes(b"changed after validation")
        return metadata

    monkeypatch.setattr(asset_store, "inspect_asset_bytes", inspect_then_replace)
    store = asset_store.AssetStore(tmp_path / "assets")
    result = store.persist(RawGlyphRecord(character="山", dataset="test", asset_path=source))
    assert (tmp_path / result.url.lstrip("/")).read_bytes() == original
    assert result.checksum == sha256(original).hexdigest()


def test_mismatched_cache_entry_is_never_reused_or_overwritten(tmp_path):
    store = asset_store.AssetStore(tmp_path / "assets")
    glyph = RawGlyphRecord(character="山", dataset="test", asset_bytes=raster("L", "PNG"))
    result = store.persist(glyph)
    target = tmp_path / result.url.lstrip("/")
    target.write_bytes(b"wrong")
    with pytest.raises(ValueError, match="does not match"):
        store.persist(glyph)
    assert target.read_bytes() == b"wrong"


def test_oriented_colour_and_alpha_preserve_source_bytes():
    rgba = np.array([[[250, 2, 3, 255], [0, 140, 190, 127], [0, 0, 0, 0]],
                     [[23, 18, 17, 89], [12, 34, 56, 255], [65, 43, 21, 0]]], dtype=np.uint8)
    raw = pixels.png(rgba)
    # PNG eXIf with TIFF orientation 6, 90 degrees clockwise.
    fields = bytes.fromhex("4d4d002a00000008000101120003000000010006000000000000")
    chunk = b"eXIf" + fields
    raw = raw[:33] + struct.pack(">I", len(fields)) + chunk + struct.pack(">I", zlib.crc32(chunk)) + raw[33:]
    display, suffix = decode_display_raster(raw)
    np.testing.assert_array_equal(display, np.rot90(rgba, -1))
    meta = inspect_asset_bytes(raw)
    assert (suffix, meta.width, meta.height) == (".png", 2, 3)
    assert meta.checksum == sha256(raw).hexdigest()


def test_bmp_size_checked_before_decode(monkeypatch):
    import cv2
    data = bytearray(raster("L", "BMP"))
    struct.pack_into("<ii", data, 18, 16000, 16000)
    monkeypatch.setattr(cv2, "imdecode", lambda *_: pytest.fail("decoded oversized bitmap"))
    with pytest.raises(ValueError, match="Excessive"):
        decode_display_raster(bytes(data))


def test_png_crop_rejects_animation_and_header_mismatch():
    raw = raster("L", "PNG")
    with pytest.raises(ValueError, match="dimensions"):
        pixels.decode(raw, ("PNG",), expected=(7, 4))
    control = b"acTL" + struct.pack(">II", 2, 0)
    animated = raw[:33] + struct.pack(">I", 8) + control + struct.pack(">I", zlib.crc32(control)) + raw[33:]
    with pytest.raises(ValueError, match="still"):
        pixels.decode(animated, ("PNG",), still=True)
    with pytest.raises(ValueError):
        pixels.decode(raw[:40])


def test_signed_tiff_inspection_and_embedding_never_import_imagemath(monkeypatch, tmp_path):
    import sys
    for name in ("PIL", "PIL.ImageMath", "PIL._imagingmath"):
        monkeypatch.setitem(sys.modules, name, None)
    data = raster("I", "TIFF")
    assert inspect_asset_bytes(data).bbox == [2.0, 1.0, 1.0, 1.0]
    image, extension = decode_display_raster(data)
    assert extension == ".tiff" and image[1, 2].tolist() == [0, 0, 0, 255]
    (tmp_path / "sample.tiff").write_bytes(data)
    actual = EmbeddingService(tmp_path).embed_glyph(SimpleNamespace(asset_url="/assets/sample.tiff"))
    np.testing.assert_array_equal(actual, VisualGlyphEmbedder.embed_image(image))
