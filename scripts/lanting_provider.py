"""Example third-party v1 plugin. Convert a pinned Commons scan and editorial boxes, entirely offline."""
from __future__ import annotations

import argparse
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
import pyvips
from visual_raster import raster

from build_regional_packs import page
from historical_packs import make_glyph, write_pack
from app.providers.base import RawGlyphRecord
from app.providers.pack_v1 import LocalChunks, PackProviderV1

NAME = "蘭亭序（神龍本，古摹本）"


def occurrences(meta: dict, image: np.ndarray):
    # Retain occurrence and pack IDs from the original independent study pack.
    source = dict(page=Path(meta["image"]).name, source_checksum=meta["sha256"], page_sha256=meta["sha256"],
                  processing="ink-mask", material_class="calligraphy-copy", glyph_review="pending",
                  attribution=meta["attribution"], record_uri=meta["institution_uri"], image_uri=meta["image_uri"],
                  file_record_uri=meta["record_uri"], source_dimensions=list(image.shape[1::-1]))
    masks = set()
    for item in meta["labels"]:
        x, y, w, h = item["source_bbox"]
        if not (0 <= x < x + w <= image.shape[1] and 0 <= y < y + h <= image.shape[0]):
            raise ValueError("Invalid annotation")
        # Suppress vermilion and paper texture without generating replacement strokes.
        red = image[y:y+h, x:x+w, 0]
        smooth = pyvips.Image.new_from_array(red).median(3).numpy()
        channel = (red * .7 + smooth * .3).astype(np.uint8)
        alpha = np.clip(np.rint((128 - np.arange(256)) * 2.93), 0, 255).astype(np.uint8)[channel]
        ink = np.full((*red.shape, 4), (22, 20, 18, 0), np.uint8)
        ink[..., 3] = alpha
        buf = BytesIO(raster.png(ink))
        digest = sha256(buf.getvalue()).digest()
        if digest in masks or alpha.max() < 128:
            raise ValueError("Duplicate or empty mask")
        masks.add(digest)
        record = RawGlyphRecord(
            character=item["text"], dataset=NAME, work=NAME, style="行书", source_uri=meta["record_uri"],
            license=meta["license"], license_url=meta["license_uri"],
            variant=dict(id=f"lting:{x}:{y}", type="historical"),
            culture=dict(writing_tradition="Chinese", script="Han"),
            rights=dict(commercial_use=True, derivatives_allowed=True, redistribution_allowed=True,
                        research_use=True, attribution_required=False, share_alike_required=False,
                        font_license=False, font_export_allowed=False),
            metadata=dict(**source, source_bbox=item["source_bbox"], column=item["column"]))
        yield make_glyph(record, png=buf.getvalue(),
                         changes="Selected native crop. Red-channel mask, 30% 3px median blend, linear alpha 128 to 41.")


class LantingPlugin:
    def build(self, output: Path):
        meta, image = page("lanting", False)
        return write_pack(output, occurrences(meta, image), pack_id="study-lanting-shenlong",
                          name=NAME, source=meta["record_uri"], version="1")

    def chunks(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "pack"
            index = self.build(path)
            yield from LocalChunks(path / p["file"] for p in index["chunks"]).chunks()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fetch", action="store_true", help="Fetch and verify the pinned scan once")
    parser.add_argument("--output", type=Path, help="New directory for editor-ready chunks")
    args = parser.parse_args()
    if args.fetch:
        page("lanting", True)
    plugin = LantingPlugin()
    if args.output:
        index = plugin.build(args.output)
        print(index["count"], index["characters"], index["chunks"][0]["sha256"])
    else:
        print("Validated occurrences:", sum(1 for _ in PackProviderV1(plugin).iter_records()))
