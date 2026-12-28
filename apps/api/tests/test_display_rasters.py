"""Synthetic fixtures for the local glyph image trust boundary."""
from hashlib import sha256
from io import BytesIO
from types import SimpleNamespace

import numpy as np
import pytest
from PIL import Image, ImageOps

from app.providers.base import RawGlyphRecord
from app.services import asset_store
from app.services.embedding_service import EmbeddingService, VisualGlyphEmbedder
from app.utils.image_meta import decode_display_raster, inspect_asset_bytes


def raster(mode, kind):
    image = Image.new(mode, (8, 4), 255)
    image.putpixel((2, 1), -20 if mode == "I" else 0)
    stream = BytesIO()
    image.save(stream, format=kind)
    return stream.getvalue()


@pytest.mark.parametrize("mode,kind", [
    ("I", "TIFF"), ("L", "TIFF"), ("L", "JPEG"), ("L", "PNG"), ("L", "BMP"), ("L", "WEBP")
])
def test_display_and_embeddings_preserve_supported_rasters(tmp_path, mode, kind):
    data = raster(mode, kind)
    with Image.open(BytesIO(data)) as source:
        reference = ImageOps.exif_transpose(source)
    display, extension = decode_display_raster(data)
    assert display.mode != "I"
    assert display.convert("RGBA").tobytes() == reference.convert("RGBA").tobytes()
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
    Image.init()
    monkeypatch.setitem(Image.OPEN, "GIF", (unexpected, None))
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
