"""Offline, additive interfaces for third-party tools. No upload or model loading."""
from __future__ import annotations

import base64
from functools import lru_cache
from hashlib import sha256
import json
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from app.config import PROJECT_ROOT
from app.domain import require_rights
from app.routes.compose import _service
from app.routes.deps import get_session
from app.routes.search import search
from app.routes.glyphs import get_glyph
from app.schemas import BatchComposeRequest, CanvasConfig, ProjectDocument
from app.utils.paths import ensure_within

router = APIRouter(prefix="/v1", tags=["tools-v1"])
router.add_api_route("/glyphs", search, methods=["GET"], operation_id="search_glyphs_v1")
router.add_api_route("/glyphs/{glyph_id}", get_glyph, methods=["GET"], operation_id="read_glyph_v1")


@lru_cache(maxsize=1)
def _relations() -> dict:
    return json.loads((PROJECT_ROOT / "samples/unihan.json").read_text(encoding="utf-8"))


class VariantLinks(BaseModel):
    character: str
    source_uri: str
    source_sha256: str
    relations: dict[str, list[str]]


@router.get("/variants", operation_id="find_variants_v1")
def variants(character: str = Query(min_length=1, max_length=32)) -> VariantLinks:
    """Direct Unihan links only. No folding, transitive expansion or substitution."""
    data = _relations()
    links = data["variants"].get(character, {})
    return VariantLinks(character=character, source_uri=data["source_uri"], source_sha256=data["source_sha256"],
                        relations={prop: list(value) for prop, value in links.items()})


class ArtworkRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=False)
    text: str = Field(min_length=1, max_length=1000)
    writing_tradition: Literal["Chinese", "Japanese", "Korean"]
    provenance_type: Literal["original", "font"] = "original"
    dataset: str | None = Field(None, min_length=1, max_length=128)
    work: str | None = Field(None, min_length=1, max_length=256)
    style: str | None = Field(None, min_length=1, max_length=64)
    commercial_only: bool = False
    layout: Literal["vertical-rtl", "horizontal-ltr", "grid"] = "vertical-rtl"
    columns: int = Field(6, ge=1, le=50)
    cell: int = Field(160, ge=48, le=1024)
    gap: int = Field(12, ge=0, le=500)
    margin: int = Field(64, ge=0, le=1000)


class ArtworkResult(BaseModel):
    project: ProjectDocument
    missing: list[str]
    resolved_characters: int
    total_characters: int


@router.post("/works", operation_id="create_artwork_v1")
def create_artwork(payload: ArtworkRequest, request: Request, session: Session = Depends(get_session)) -> ArtworkResult:
    """Generate a portable Project v2 from local raster glyphs. Missing characters keep their slots."""
    engine = _service(request)
    lines = engine.lines(payload.text)
    count = sum(map(len, lines))
    if not count:
        raise HTTPException(422, "Text must contain a non-space character")
    if payload.layout == "grid":
        cols, rows = min(payload.columns, count), (count + payload.columns - 1) // payload.columns
    else:
        cols, rows = max(map(len, lines)), len(lines)
        if payload.layout == "vertical-rtl":
            cols, rows = rows, cols

    def extent(n: int) -> int:
        return max(100, payload.margin * 2 + n * payload.cell + (n - 1) * payload.gap)

    width, height = extent(cols), extent(rows)
    if max(width, height) > 8000 or width * height > 20_000_000:
        raise HTTPException(422, "Canvas exceeds Project v2 limits. Split the work or reduce cell size.")
    start_x = width - payload.margin - payload.cell if payload.layout == "vertical-rtl" else payload.margin
    batch = BatchComposeRequest(text=payload.text, layout=payload.layout, columns=payload.columns,
                                cell_width=payload.cell, cell_height=payload.cell, gap_x=payload.gap,
                                gap_y=payload.gap, start_x=start_x, start_y=payload.margin, style=payload.style,
                                writing_tradition=payload.writing_tradition, dataset=payload.dataset,
                                commercial_only=payload.commercial_only, use_structural_fallback=False)
    root = request.app.state.settings.assets_dir
    remaining = 24 * 1024 * 1024
    try:
        result = engine.compose(session, batch, provenance=payload.provenance_type, work=payload.work)
        embedded: dict[str, str] = {}
        for placement in result.placements:
            glyph = placement.glyph
            require_rights(glyph.source.rights, bundle=True, derivative=True, commercial=payload.commercial_only)
            asset = glyph.asset
            if glyph.source.dataset == "Demo" or not glyph.source.license:
                raise HTTPException(422, "Choose a licensed, non-demo dataset")
            if not asset.url.startswith("/assets/") or asset.type != "raster" or not asset.checksum:
                raise HTTPException(422, "Artwork requires local raster assets with checksums")
            if asset.checksum not in embedded:
                path = ensure_within(root, root / asset.url.removeprefix("/assets/"))
                with path.open("rb") as stream:
                    data = stream.read(remaining + 1)
                if len(data) > remaining:
                    raise HTTPException(413, "Artwork assets exceed 24 MiB")
                mime = ("png" if data.startswith(b"\x89PNG\r\n\x1a\n") else
                        "jpeg" if data.startswith(b"\xff\xd8\xff") else None)
                if sha256(data).hexdigest() != asset.checksum or not mime:
                    raise HTTPException(422, "Expected a verified local PNG or JPEG")
                embedded[asset.checksum] = f"data:image/{mime};base64," + base64.b64encode(data).decode("ascii")
            asset.url = embedded[asset.checksum]
            remaining -= len(asset.url) * 3 // 4
            if remaining < 0:
                raise HTTPException(413, "Artwork assets exceed 24 MiB")
    except (ValueError, OSError) as exc:
        raise HTTPException(422, "Check local files and derivative, redistribution and commercial permissions") from exc
    project = ProjectDocument(canvas=CanvasConfig(width=width, height=height), text=payload.text,
                              glyphs=[placement.glyph for placement in result.placements])
    return ArtworkResult(project=project, missing=result.missing, resolved_characters=result.resolved_characters,
                         total_characters=result.total_characters)
