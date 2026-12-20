"""Convert reviewed historical provider records to the browser's schema-1 chunks."""
from __future__ import annotations

import base64
import hashlib
import io
import json
import re
import sys
from collections.abc import Iterable
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urlsplit

import regex
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "apps/api"))
from app.domain import CharacterIdentity, GlyphVariant, ScriptMetadata, require_rights
from app.providers.base import RawGlyphRecord
from app.providers.pack_v1 import PackV1

MAX_BYTES = 32 * 1024 * 1024
MAX_GLYPHS = 256


def _http(url: str | None) -> bool:
    parts = urlsplit(url or "")
    return (parts.scheme in {"http", "https"} and bool(parts.hostname)
            and parts.username is None and parts.password is None)


def make_glyph(record: RawGlyphRecord, *, png: bytes, changes: str) -> dict:
    """Preserve the upstream occurrence, licence, transcription and transformation."""
    require_rights(record.rights, bundle=True, derivative=True)
    metadata = record.metadata
    if (record.provenance_type != "original" or not (record.license or "").strip()
            or not _http(record.source_uri) or (record.license_url and not _http(record.license_url))
            or not changes.strip() or not (metadata.get("attribution") or "").strip()
            or not re.fullmatch("[0-9a-f]{64}", metadata.get("source_checksum") or "")):
        raise ValueError("Historical pack requires a credited, licensed source and checksum")
    identity = CharacterIdentity.model_validate(record.identity or {"text": record.character})
    if (identity.text != record.character or not record.character.strip()
            or not regex.fullmatch(r"\X", record.character)):
        raise ValueError("Each historical occurrence requires one grapheme")
    variant = GlyphVariant.model_validate(record.variant)
    box = metadata.get("source_bbox")
    if (not variant.id or not variant.id.strip() or metadata.get("page") in (None, "")
            or not isinstance(box, (list, tuple)) or len(box) != 4
            or not all(type(n) is int for n in box) or min(box[:2]) < 0 or min(box[2:]) < 1):
        raise ValueError("Missing occurrence identifier, page or source bounding box")
    if not 0 < len(png) <= 16 * 1024 * 1024:
        raise ValueError("Invalid crop size")
    with Image.open(io.BytesIO(png), formats=["PNG"]) as image:
        width, height = image.size
        if (max(image.size) > 8192 or width * height > 16_000_000 or image.is_animated):
            raise ValueError("Invalid crop dimensions or animation")
        image.load()
    checksum = hashlib.sha256(png).hexdigest()
    source = {
        **ScriptMetadata.model_validate(record.culture).model_dump(exclude_none=True),
        "dataset": record.dataset, "work": record.work, "style": record.style,
        "calligrapher": record.calligrapher, "dynasty": record.dynasty,
        "source_role": "historical-original", "source_uri": record.source_uri,
        "license": record.license, "license_url": record.license_url, "rights": record.rights,
        **{key: metadata[key] for key in ("source_checksum", "attribution", "dataset_version",
                                         "license_text") if key in metadata},
    }
    asset = {
        "type": "raster", "url": "data:image/png;base64," + base64.b64encode(png).decode("ascii"),
        "width": width, "height": height, "bbox": [0, 0, width, height], "checksum": checksum,
    }
    if metadata.get("processing") == "ink-mask":
        asset["processing"] = "ink-mask"
    return {
        "id": variant.id, "character": record.character, "identity": identity.model_dump(exclude_none=True),
        "variant": variant.model_dump(exclude_none=True), "source": source, "asset": asset,
        "transform": dict(x=0, y=0, scaleX=1, scaleY=1, rotation=0, skewX=0, skewY=0),
        "appearance": dict(opacity=1, blendMode="multiply"), "provenance": dict(type="original"),
        "metadata": {**metadata, "changes": changes, "derivative_license": record.license,
                     "history_unverified": True},
    }


def _encode(value: object) -> bytes:
    return json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode()


def write_pack(output: Path, glyphs: Iterable[dict], *, pack_id: str, name: str,
               source: str, version: str) -> dict:
    """Write one bounded chunk at a time and publish the directory only on success."""
    if (not re.fullmatch("[a-z][a-z0-9-]{1,47}", pack_id)
            or not re.fullmatch("[a-zA-Z0-9._-]{1,32}", version)
            or name.strip() in ("", "Demo", "个人字库") or len(name.encode("utf-16-le")) > 192
            or not source.strip() or len(source.encode("utf-16-le")) > 512):
        raise ValueError("Invalid glyph pack header")
    if output.exists():
        raise FileExistsError(f"Choose a new pack directory: {output}")
    header = dict(schema_version=1, id=pack_id, name=name.strip(), version=version, source=source.strip())
    prefix = _encode(header)[:-1] + b',"glyphs":['
    suffix = b"]}\n"
    overhead = len(prefix) + len(suffix)
    chunks = []
    identities, characters = set(), set()
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent) as stage:
        folder = Path(stage) / "pack"
        folder.mkdir()
        rows = []
        size = overhead

        def flush():
            filename = f"part-{len(chunks) + 1:05d}.json"
            data = prefix + b",".join(rows) + suffix
            PackV1.model_validate_json(data, strict=True)
            (folder / filename).write_bytes(data)
            chunks.append(dict(file=filename, sha256=hashlib.sha256(data).hexdigest(),
                               count=len(rows), bytes=len(data)))
            rows.clear()

        for glyph in glyphs:
            identity = glyph["variant"]["id"]
            if identity in identities:
                raise ValueError("Duplicate occurrence identifier")
            identities.add(identity)
            characters.add(glyph["character"])
            upstream = glyph["source"]["dataset"]
            if upstream != header["name"]:
                glyph = {**glyph, "source": {**glyph["source"], "dataset": header["name"]},
                         "metadata": {**glyph["metadata"], "upstream_dataset": upstream}}
            row = _encode(glyph)
            if len(row) + overhead > MAX_BYTES:
                raise ValueError("Single occurrence exceeds chunk limit")
            if rows and (len(rows) == MAX_GLYPHS or size + len(row) + 1 > MAX_BYTES):
                flush()
                size = overhead
            size += len(row) + bool(rows)
            rows.append(row)
        if not rows:
            raise ValueError("Empty pack")
        flush()
        index = dict(**header, count=len(identities), characters=len(characters), chunks=chunks)
        (folder / "index.json").write_bytes(_encode(index) + b"\n")
        folder.rename(output)
    return index
