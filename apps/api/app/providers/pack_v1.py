"""Strict data-only plugin boundary for authorized browser-compatible historical chunks."""
from __future__ import annotations

import base64
import json
import re
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from typing import Iterable, Iterator, Literal, Protocol

from PIL import Image
from pydantic import BaseModel, ConfigDict, Field, HttpUrl, TypeAdapter, model_validator
import regex

from app.domain import ScriptMetadata, require_rights
from app.providers.base import DatasetProvider, RawGlyphRecord
from app.schemas import GlyphRead

MAX_CHUNK = 32 * 1024 * 1024
PNG_PREFIX = "data:image/png;base64,"
URL = TypeAdapter(HttpUrl)


class PackV1(BaseModel):
    """One browser chunk. Validate the complete chunk before yielding any records."""

    model_config = ConfigDict(allow_inf_nan=False)
    schema_version: Literal[1]
    id: str = Field(pattern="^[a-z][a-z0-9-]{1,47}$")
    name: str = Field(min_length=1, max_length=96)
    version: str = Field(pattern="^[a-zA-Z0-9._-]{1,32}$")
    source: str = Field(min_length=1, max_length=256)
    glyphs: list[GlyphRead] = Field(min_length=1, max_length=256)

    @model_validator(mode="after")
    def verify(self) -> PackV1:
        if not self.name.strip() or not self.source.strip() or self.name in ("Demo", "个人字库"):
            raise ValueError("Use a distinct publisher and dataset name")
        seen = set()
        for g in self.glyphs:
            s, a, meta = g.source, g.asset, g.metadata
            if ("type" not in g.provenance.model_fields_set or g.provenance.type != "original" or
                    g.variant.type != "historical" or g.variant.font_glyph_id is not None or
                    s.source_role not in (None, "historical-original") or s.rights.get("font_license") or
                    meta.get("font_id") is not None or not g.character.strip() or
                    not regex.fullmatch(r"\X", g.character) or not g.variant.id or g.variant.id in seen):
                raise ValueError("Expected a unique historical occurrence with one grapheme")
            seen.add(g.variant.id)
            if (s.dataset != self.name or not (s.work or "").strip() or not (s.license or "").strip()
                    or not (s.attribution or "").strip() or not regex.fullmatch("[0-9a-f]{64}", s.source_checksum or "")):
                raise ValueError("Missing attribution, work, licence or source checksum")
            for uri in (s.source_uri, s.license_url):
                url = URL.validate_python(uri)
                if url.username or url.password:
                    raise ValueError("Source URLs must not contain credentials")
            require_rights(s.rights, bundle=True, derivative=True)
            license_id = regex.sub(r"[\s_-]+", "-", s.license.strip().upper())
            cc_url = regex.search(r"creativecommons\.org/licenses/([a-z-]+)/([0-9.]+)", s.license_url.lower())
            if cc_url and license_id != f"CC-{cc_url[1].upper()}-{cc_url[2]}":
                raise ValueError("Licence and Creative Commons URL disagree")
            if license_id.startswith("CC-BY"):
                if "-ND" in license_id or ("-NC" in license_id and s.rights.get("commercial_use") is not False):
                    raise ValueError("Incompatible Creative Commons permissions")
                if s.rights.get("attribution_required") is not True or (
                        "-SA" in license_id and s.rights.get("share_alike_required") is not True):
                    raise ValueError("Missing Creative Commons obligations")
                s.license = license_id
            box = meta.get("source_bbox")
            if (not isinstance(meta.get("page"), (str, int)) or not str(meta["page"]).strip()
                    or not isinstance(box, list) or len(box) != 4 or not all(type(n) is int for n in box)
                    or min(box[:2]) < 0 or min(box[2:]) <= 0):
                raise ValueError("Expected a source page and xywh rectangle")
            if (a.type != "raster" or not a.url.startswith(PNG_PREFIX) or a.processing not in (None, "ink-mask")
                    or max(a.width, a.height) > 8192 or a.width * a.height > 16_000_000):
                raise ValueError("Only bounded, embedded PNG images are accepted")
            data = base64.b64decode(a.url[len(PNG_PREFIX):], validate=True)
            if len(data) > 16 * 1024 * 1024 or sha256(data).hexdigest() != a.checksum:
                raise ValueError("PNG size or digest mismatch")
            with Image.open(BytesIO(data), formats=["PNG"]) as image:
                if image.size != (a.width, a.height) or image.is_animated:
                    raise ValueError("Expected a still image matching the declared dimensions")
                image.load()
        return self


class GlyphPluginV1(Protocol):
    """Trusted code supplies data only. No plugin discovery, code loading or network access."""

    def chunks(self) -> Iterable[bytes]: ...


class LocalChunks:
    def __init__(self, paths: Iterable[Path]):
        self.paths = paths

    def chunks(self) -> Iterator[bytes]:
        for path in self.paths:
            if path.is_dir():
                yield from self._indexed(path)
                continue
            with path.open("rb") as stream:
                yield stream.read(MAX_CHUNK + 1)

    @staticmethod
    def _indexed(folder: Path) -> Iterator[bytes]:
        """Validate the receipt and stream only sibling files named by it."""
        index = folder / "index.json"
        if not index.is_file() or index.is_symlink() or index.stat().st_size > 2 * 1024**2:
            raise ValueError("Expected a bounded pack index")
        receipt = json.loads(index.read_bytes())
        if (not isinstance(receipt, dict) or receipt.get("schema_version") != 1 or
                not isinstance(receipt.get("chunks"), list) or not receipt["chunks"]):
            raise ValueError("Invalid pack index")
        names = set()
        total = 0
        for chunk in receipt["chunks"]:
            name = chunk.get("file") if isinstance(chunk, dict) else None
            if (not isinstance(name, str) or not re.fullmatch(r"part-[0-9]{5}\.json", name) or name in names
                    or type(chunk.get("bytes")) is not int or not 0 < chunk["bytes"] <= MAX_CHUNK
                    or type(chunk.get("count")) is not int or not 0 < chunk["count"] <= 256
                    or not isinstance(chunk.get("sha256"), str) or not re.fullmatch("[0-9a-f]{64}", chunk["sha256"])):
                raise ValueError("Invalid pack index entry")
            names.add(name)
            total += chunk["count"]
        if total != receipt.get("count"):
            raise ValueError("Invalid pack count")
        for chunk in receipt["chunks"]:
            path = folder / chunk["file"]
            if not path.is_file() or path.is_symlink() or path.stat().st_size != chunk["bytes"]:
                raise ValueError("Missing or invalid pack file")
            with path.open("rb") as stream:
                data = stream.read(MAX_CHUNK + 1)
            if len(data) != chunk["bytes"] or sha256(data).hexdigest() != chunk["sha256"]:
                raise ValueError("Pack digest mismatch")
            header = json.loads(data)
            if (not isinstance(header, dict) or any(header.get(k) != receipt.get(k)
                                                  for k in ("id", "name", "version", "source"))
                    or not isinstance(header.get("glyphs"), list) or len(header["glyphs"]) != chunk["count"]):
                raise ValueError("Pack header mismatch")
            del header
            yield data


class PackProviderV1(DatasetProvider):
    name = "calligra.pack.v1"

    def __init__(self, plugin: GlyphPluginV1):
        self.plugin = plugin

    def iter_records(self) -> Iterator[RawGlyphRecord]:
        for data in self.plugin.chunks():
            if not isinstance(data, bytes) or not 0 < len(data) <= MAX_CHUNK:
                raise ValueError("Expected a JSON chunk up to 32 MiB")
            pack = PackV1.model_validate_json(data, strict=True)
            for i, glyph in enumerate(pack.glyphs):
                source = glyph.source
                culture = ScriptMetadata.model_validate(source.model_dump()).model_dump()
                culture["source_collection"] = pack.source
                yield RawGlyphRecord(
                    character=glyph.character, dataset=pack.name, source_index=i,
                    work=source.work, style=source.style, dynasty=source.dynasty, calligrapher=source.calligrapher,
                    asset_bytes=base64.b64decode(glyph.asset.url[len(PNG_PREFIX):], validate=True),
                    original_filename="crop.png", license=source.license, license_url=source.license_url,
                    rights=source.rights, source_uri=source.source_uri, provenance_type="original",
                    culture=culture, identity=glyph.identity.model_dump(), variant=glyph.variant.model_dump(),
                    metadata={**glyph.metadata, "source_uri": source.source_uri, "source_role": "historical-original",
                              "pack_id": pack.id, "dataset_version": pack.version, "history_unverified": True,
                              "processing": glyph.asset.processing, "attribution": source.attribution,
                              "source_checksum": source.source_checksum, "license_text": source.license_text},
                )
