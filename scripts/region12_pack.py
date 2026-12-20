"""Bundle one opt-in, pending-review research collection with original locators."""
from __future__ import annotations

import argparse
from collections import Counter
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
from urllib.parse import quote
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from PIL import Image

from historical_packs import ROOT, make_glyph, write_pack
from region12_catalogue import align, transcription
from region12_extract import SOURCES, image_uri, page_image, pdf
from region12_segment import LIGHT_PAPER, ink_mask, quality
from app.domain import unicode_script
from app.providers.base import RawGlyphRecord
from app.services.historical_ocr import PROFILES

NPM = {
    "200335315": (2608, "文震孟", "明", "楷书"),
    "200326982": (1588, "金士松", "清", "楷书"),
    "200351280": (3017, "錢維城", "清", "楷书"),
    "200325808": (36412, None, "元", "行书"),
    "200353385": (3109, "錢陳群", "清", "行书"),
    "200350720": (29090, "柳公權", "唐", "楷书"),
    "200351946": (20332, "裴休", "唐", "楷书"),
    "200352400": (33063, "顏真卿", "唐", "楷书"),
    "200351494": (20595, "歐陽詢", "唐", "楷书"),
}
REGIONS = {
    "kr": ("미검수 · 高麗史 목판본", ["164465791", "164465860"]),
    "cn": ("待校 · 故宮法書與拓本", [key for key in SOURCES if key in NPM and key != "200351494"]),
    "jcg": ("待校 · 九成宮醴泉銘", ["200351494"]),
}
CHANGES = ("Extracted original JPEG from PDF. Cropped native pixels, adjusted local contrast, "
           "converted to a black ink alpha mask and suppressed some isolated edge marks. "
           "Machine labels and segmentation pending review.")
CC = "https://creativecommons.org/licenses/by/4.0/"


def description(key):
    size, digest, path, first, last = SOURCES[key]
    name = path.split("/")[-1]
    record = "https://commons.wikimedia.org/wiki/File:" + quote(name)
    common = dict(source_checksum=digest, bytes=size, image_uri=image_uri(key), commons_uri=record,
                  first_page=first, last_page=last)
    if key in NPM:
        identifier, author, dynasty, style = NPM[key]
        work = name.split("_", 1)[1][:-4].replace("_", " ")
        return dict(**common, work=work, calligrapher=author, dynasty=dynasty, style=style,
                    material_class="rubbing" if "贈拓" in name else "calligraphy",
                    attribution=work + "。國立故宮博物院，台北，CC BY 4.0 @ www.npm.gov.tw",
                    license="CC-BY-4.0", license_url=CC,
                    source_uri=f"https://digitalarchive.npm.gov.tw/opendata/Pub/Detail?id={identifier}&dep=P&mode=full")
    work = "高麗史 木板本 " + name.split("_")[1]
    return dict(**common, work=work, calligrapher=None, dynasty=None, style=None, source_uri=record,
                material_class="print", license="Public Domain (PD-scan, PD-South Korea)",
                license_url=record + "#Licensing",
                attribution=f"{work}, 국립중앙도서관 CNTS-00082399945 (2002 facsimile), "
                            "original held by 프랑스동양언어문화학교, via Wikimedia Commons")


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def crowded(mask):
    """Reject ruling lines and dense neighbouring strokes in handwritten margins."""
    ink = mask > 108
    for axis in (ink, ink.T):
        depth = max(3, round(.04 * len(axis)))
        for strip in (axis[:depth], axis[-depth:]):
            if strip.mean() > .10 or strip.mean(axis=1).max() > .55:
                return True
    return False


def occurrences(folder, cache, keys, audit):
    hashes = set()
    for key in keys:
        source = description(key)
        reader = pdf(key, cache)
        labels = cache / f"{key}.labels.json"
        pages = json.loads(labels.read_bytes())
        if [p["number"] for p in pages] != list(range(source["first_page"], source["last_page"] + 1)):
            raise ValueError("Incomplete OCR run")
        chinese = key in NPM
        readings = iter(align(transcription(reader), pages)) if chinese else None
        counts, filters = Counter(), Counter()
        for page in pages:
            filters.update(page["counts"])
            number = page["number"]
            raw, pixels = page_image(reader, number)
            checksum = sha256(raw).hexdigest()
            if checksum != page["page_sha256"]:
                raise ValueError("Locator mismatch")
            locator = f"{key}-{number:03}.jpg"
            saved = False
            for cell in page["labels"]:
                if chinese:
                    match = next(readings)
                    if not match:
                        counts["unconfirmed"] += 1
                        continue
                    text, position, anchors = match
                    first, a, second, b, x, y, w, h = cell
                else:
                    text, a, b, x, y, w, h = cell
                    first = second = text
                    position, anchors = None, 0
                if not (0 <= x < x+w <= pixels.shape[1] and 0 <= y < y+h <= pixels.shape[0]):
                    raise ValueError("Outside page")
                alpha = ink_mask(pixels[y:y+h, x:x+w], None if key in LIGHT_PAPER else chinese)
                if quality(alpha):
                    raise ValueError("Mask quality changed")
                if chinese and crowded(alpha):
                    counts["crowded_margin"] += 1
                    continue
                image = Image.new("RGBA", (w, h))
                image.putalpha(Image.fromarray(alpha))
                data = BytesIO()
                image.save(data, "PNG", compress_level=3)
                png = data.getvalue()
                image_hash = sha256(png).digest()
                if image_hash in hashes:
                    counts["duplicate_png"] += 1
                    continue
                hashes.add(image_hash)
                if not saved:
                    (folder / "pages" / locator).write_bytes(raw)
                    saved = True
                    counts["locators"] += 1
                if position is not None:
                    evidence = "catalogue+two" if first == second == text and b >= 80 else "catalogue+one"
                else:
                    evidence = "two-model"
                counts[evidence] += 1
                meta = dict(source_bbox=[x, y, w, h], page=locator, pdf_page=number, page_member=locator,
                            page_sha256=checksum, processing="ink-mask", glyph_review="pending",
                            annotation="Machine suggestion only / 待校 / 미검수 / 未校訂",
                            evidence=evidence, transcription_index=position, matching_neighbours=anchors,
                            hanmun_ko=[first, a], ppocr_zh=[second, b])
                for field in ("attribution", "source_checksum", "image_uri", "material_class", "commons_uri"):
                    meta[field] = source[field]
                variant = f"commons:{key}:{number}:{x}:{y}:{w}:{h}"
                record = RawGlyphRecord(
                    character=text, dataset=source["work"],
                    **{k: source[k] for k in ("source_uri", "license", "license_url", "work",
                                               "style", "dynasty", "calligrapher")},
                    variant=dict(type="historical", id=variant),
                    culture=dict(writing_tradition="Chinese" if chinese else "Korean", script=unicode_script(text)),
                    rights=dict(derivatives_allowed=True, redistribution_allowed=True, commercial_use=True,
                                research_use=True, attribution_required=chinese, share_alike_required=False,
                                font_license=False, font_export_allowed=False),
                    metadata=meta)
                yield make_glyph(record, png=png, changes=CHANGES)
        audit[key] = dict(**source, labels_sha256=digest(labels), filters=filters, counts=counts)
        print(key, dict(counts), flush=True)


def archive(folder):
    files = sorted(p for p in folder.rglob("*") if p.is_file())
    receipt = folder / "SHA256SUMS"
    receipt.write_text("".join(f"{digest(p)}  {p.relative_to(folder).as_posix()}\n" for p in files),
                       encoding="utf-8", newline="\n")
    output = folder.with_suffix(".zip")
    with ZipFile(output, "x") as out:
        for path in [*files, receipt]:
            name = path.relative_to(folder).as_posix()
            entry = ZipInfo(name)
            entry.create_system = 3
            out.writestr(entry, path.read_bytes(), compress_type=ZIP_DEFLATED, compresslevel=5)
    with ZipFile(output) as check:
        if check.testzip() is not None:
            raise ValueError("Damaged archive")
    checksum = digest(output)
    output.with_suffix(".zip.sha256").write_text(f"{checksum}  {output.name}\n", encoding="ascii", newline="\n")
    print(output.name, output.stat().st_size, checksum)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("region", choices=list(REGIONS))
    parser.add_argument("--cache", type=Path, default=ROOT / "work/v12/regional")
    parser.add_argument("--output", type=Path, default=ROOT / "work/v12")
    parser.add_argument("--cc", type=Path, default=ROOT / "work/corpus/CC-BY-4.0.txt")
    args = parser.parse_args()
    cn = args.region != "kr"
    title, keys = REGIONS[args.region]
    pack_id = "review-" + args.region + "-012"
    folder = args.output / ("calligra-" + pack_id)
    folder.mkdir(parents=True)
    (folder / "pages").mkdir()
    if cn:
        if digest(args.cc) != "9ba9550ad48438d0836ddab3da480b3b69ffa0aac7b7878b5a0039e7ab429411":
            raise ValueError("Unexpected CC BY 4.0 text")
        (folder / "CC-BY-4.0.txt").write_bytes(args.cc.read_bytes())
    sources = {}
    index = write_pack(folder / "pack", occurrences(folder, args.cache, keys, sources),
                       pack_id=pack_id, name=title, version="1",
                       source="National Palace Museum, Taipei" if cn else "국립중앙도서관 CNTS-00082399945")
    models = {k: dict(model_sha256=PROFILES[k].model.digest, alphabet_sha256=PROFILES[k].alphabet.digest)
              for k in ("hanmun_ko", "ppocr_zh")}
    report = dict(count=index["count"], characters=index["characters"], review="pending",
                  changes=CHANGES, models=models, sources=sources)
    (folder / "manifest.json").write_bytes((json.dumps(report, ensure_ascii=False, indent=2) + "\n").encode())
    lines = [f"# {title}", "", "研究候选，未经人工逐字校订。机器可能误识、切字不完整或带有邻字残迹。请先核对原页。",
             "Machine suggestions only. Check labels and crops against the scans before use.",
             "연구용 미검수 후보입니다. 원본 대조가 필요합니다. 研究用の未校訂候補です。原本と照合してください。",
             "", "解压后在字库导入中同时选择 pack 内 index.json 和所有 part-*.json。定位时选择 pages 内对应原页。",
             "Extract first. Import every JSON file in pack together. Select the matching pages JPEG to locate a crop.",
             "manifest.json records PDF and OCR digests, edition metadata and filter counts. Coordinates are native xywh.",
             "", CHANGES, "", "## Sources", ""]
    for key, source in sources.items():
        lines.extend([source["attribution"], source["license"], source["license_url"], source["source_uri"],
                      source["commons_uri"], ""])
    (folder / "README.md").write_bytes("\n".join(lines).encode())
    print(index["count"], index["characters"], len(index["chunks"]), flush=True)
    archive(folder)


if __name__ == "__main__":
    main()
