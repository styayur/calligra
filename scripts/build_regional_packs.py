"""Create optional historical packs from fixed, locally verified page images."""
from __future__ import annotations

import argparse
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
from urllib.request import Request, urlopen

from PIL import Image, ImageFilter, ImageOps

from historical_packs import ROOT, make_glyph, write_pack
from app.domain import unicode_script
from app.providers.base import RawGlyphRecord

PAGES = {
    "wang-epitaph": ("北魏王君墓誌碑額墨拓本", "rubbing", "篆书"),
    "snow": ("快雪時晴帖（传王羲之，摹本）", "calligraphy-copy", "行书"),
    "eonhae": ("훈민정음 언해본 (1568)", "print", None),
    "korean-brush": ("실사구시잠(實事求是箴)", "calligraphy", None),
}
FIXTURES = ROOT / "tests/fixtures/historical-page"


def page(key: str, fetch: bool) -> tuple[dict, Image.Image]:
    meta = json.loads((FIXTURES / f"{key}-manifest.json").read_text(encoding="utf-8"))
    path = (FIXTURES if key == "wang-epitaph" else ROOT / "work") / meta["image"]
    if fetch and not path.exists():
        request = Request(meta["image_uri"], headers={"User-Agent": "Calligra (https://github.com/styayur/calligra)"})
        with urlopen(request, timeout=60) as response:
            data = response.read(16 * 1024 * 1024 + 1)
        if sha256(data).hexdigest() != meta["sha256"]:
            raise ValueError(f"Unexpected download for {key}")
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("xb") as out:
            out.write(data)
    data = path.read_bytes()
    if sha256(data).hexdigest() != meta["sha256"]:
        raise ValueError(f"Page checksum mismatch for {key}")
    with Image.open(BytesIO(data), formats=["JPEG"]) as scan:
        if list(scan.size) != meta["source_dimensions"]:
            raise ValueError("Page dimensions changed")
        return meta, scan.convert("RGB")


def records(key: str, meta: dict, scan: Image.Image):
    work, material, style = PAGES[key]
    for label in meta["labels"]:
        text = label["text"]
        x, y, w, h = label["source_bbox"]
        if min(x, y) < 0 or min(w, h) <= 0 or x + w > scan.width or y + h > scan.height:
            raise ValueError("Invalid page coordinates")
        crop = scan.crop((x, y, x + w, y + h))
        # Preserve native resolution. On the darkened letter the red channel
        # separates dark ink from paper and vermilion seals.
        channel = crop.getchannel("R") if key == "snow" else crop.convert("L")
        mask = ImageOps.autocontrast(channel, cutoff=(2, 15))
        if material != "rubbing":
            mask = ImageOps.invert(mask)
        if key == "snow":
            # The paper is mottled and roughly 50 red levels above the darkest ink.
            # Smooth isolated specks while retaining the unsmoothed stroke edges.
            mask = Image.blend(mask, mask.filter(ImageFilter.MedianFilter(3)), 0.55)
            mask = mask.point(lambda v: max(0, min(255, (v - 114) * 2.4)))
        else:
            mask = mask.point(lambda v: max(0, min(255, (v - 58) * 1.4)))
        if mask.getextrema() != (0, 255):
            raise ValueError("No usable contrast")
        result = Image.new("RGBA", mask.size)
        result.putalpha(mask)
        output = BytesIO()
        result.save(output, format="PNG")
        record = RawGlyphRecord(
            character=text, dataset=work, work=work, style=style, calligrapher=meta.get("calligrapher"),
            source_uri=meta["record_uri"], license=meta["license"], license_url=meta["license_uri"],
            variant={"type": "historical", "id": f"{key}:{x}:{y}:{w}:{h}"},
            culture={"writing_tradition": meta["tradition"], "script": unicode_script(text)},
            rights=dict(derivatives_allowed=True, redistribution_allowed=True, commercial_use=True,
                        research_use=True, attribution_required=meta["license"] == "CC-BY-4.0", share_alike_required=False,
                        font_license=False, font_export_allowed=False),
            metadata={"source_bbox": label["source_bbox"], "page": meta["image"], "processing": "ink-mask",
                      "material_class": material, "glyph_review": "pending", "page_sha256": meta["sha256"],
                      "source_checksum": meta["sha256"], "attribution": meta["attribution"],
                      "image_uri": meta["image_uri"], "annotation": meta["annotation"], **meta.get("locator", {})},
        )
        changes = "Page crop and contrast-adjusted black ink mask"
        if key == "snow":
            changes += ", red-channel separation and partial median filtering"
        yield make_glyph(record, png=output.getvalue(), changes=changes)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fetch", action="store_true", help="Acquire missing pinned scans in work/")
    parser.add_argument("--output", type=Path, default=ROOT / "work/regional")
    parser.add_argument("--page", choices=list(PAGES), action="append")
    args = parser.parse_args()
    for key in args.page or PAGES:
        meta, image = page(key, args.fetch)
        if image.width * image.height > 16_000_000:
            # Retain source-space annotations and native crop pixels. Provide a
            # separate, verified page overview within the existing browser limit.
            locator = args.output / f"{key}-locator.png"
            locator.parent.mkdir(parents=True, exist_ok=True)
            with locator.open("xb") as output:
                image.resize((image.width // 2, image.height // 2), Image.Resampling.LANCZOS).save(output, "PNG")
            meta["locator"] = {"page_member": locator.name, "page_size": list(image.size),
                               "locator_sha256": sha256(locator.read_bytes()).hexdigest()}
        index = write_pack(args.output / key, records(key, meta, image), pack_id="study-" + key,
                           name=PAGES[key][0], source=meta["record_uri"], version="1")
        print(key, index["count"], index["characters"], index["chunks"][0]["sha256"])


if __name__ == "__main__":
    main()
