"""Build optional offline Japanese historical packs from pinned CODH v2 books."""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import zipfile
from collections import Counter
from pathlib import Path
from tempfile import NamedTemporaryFile, TemporaryDirectory

from PIL import Image

from historical_packs import ROOT, make_glyph, write_pack
from app.providers.codh import CODHKuzushijiProvider, CODH_ATTRIBUTION, CODH_LICENSE, CODH_URL
from app.utils.image_meta import sha256_file

# Published work titles and occurrence counts from https://codh.rois.ac.jp/char-shape/book/.
# Digests measured from the official ZIPs. No publisher signature is implied.
BOOKS = {
    "200003076": ("好色一代男", 63959, "c9f708b136ed86e4b24fb824431e5969fcfeb0dca92b1ee0fb698bc1d19ff955"),
    "200003967": ("おらが春", 11197, "bd764390f8a8a089ee7750b13d07ed2e7072131e37199e62585e056b5f7df02a"),
    # Publisher table lists 38,572. The pinned coordinate CSV contains 38,565 rows.
    "200004148": ("椿説弓張月", 38565, "bbde34eb7d5cc38be62262b46405b2dcb4329e0696557ab2da443ea664220793"),
    "200003803": ("源氏物語", 11132, "8bff12c5e246cffb837b769fafe3e1ee30062d946c6ad8b5ccfc0a4a20daa9f0"),
    "200014740": ("雨月物語", 44832, "ba9ca1cf827915ca3bdf33e5fd43dc4373a4b3e18e91e22fb9c15c69a3282aa6"),
    "200015779": ("浮世風呂", 60381, "8047355dfc968bb9b664c2c6e3c870567e0bdd9c98f4c286187b715307d4115c"),
}
CHANGES = "Calligra ink mask v1: grayscale, paper subtraction and alpha mapping at original crop size."


def archive_url(book: str) -> str:
    return f"{CODH_URL}dataset/v2/{book}.zip"


def ink_mask(raw: bytes, expected: tuple[int, int]):
    """Map grayscale to transparency using robust paper and dark-ink estimates."""
    with Image.open(io.BytesIO(raw), formats=["JPEG"]) as image:
        if image.size != expected:
            return None, "dimensions"
        if min(image.size) < 12:
            return None, "small"
        gray = image.convert("L")
    histogram = gray.histogram()
    total = gray.width * gray.height

    def percentile(percent):
        cumulative = 0
        for value, frequency in enumerate(histogram):
            cumulative += frequency
            if cumulative * 100 >= total * percent:
                return value

    black, paper = percentile(2), percentile(90)
    contrast = paper - black
    if contrast < 48:
        return None, "low-contrast"
    dark = sum(histogram[:(paper + black) // 2])
    if dark * 100 > 72 * total:
        return None, "dense"
    # Reserve the brightest tenth of the contrast range for paper texture.
    white = paper - contrast // 10
    lut = [max(0, min(255, round((white - v) * 255 / (white - black)))) for v in range(256)]
    ink = Image.new("LA", gray.size, (23, 0))
    ink.putalpha(gray.point(lut))
    buffer = io.BytesIO()
    ink.save(buffer, "PNG")
    return buffer.getvalue(), {"contrast": contrast, "ink_fraction": round(dark / total, 4)}


def page_metadata(archive: zipfile.ZipFile, book: str, page: str) -> dict:
    member = f"{book}/images/{page}.jpg"
    data = archive.read(member)
    with Image.open(io.BytesIO(data), formats=["JPEG"]) as image:
        if max(image.size) > 8192 or image.width * image.height > 16_000_000 or len(data) > 16 * 1024**2:
            raise ValueError("Excessive corrected page dimensions")
        image.load()
        return dict(page_member=member, page_size=list(image.size),
                    page_sha256=hashlib.sha256(data).hexdigest())


def build(cache: Path, output: Path, books: list[str], characters: str | None = None) -> dict:
    """Use the same validated source reader as the local SQLite importer."""
    if output.exists():
        raise FileExistsError(f"Choose a new output directory: {output}")
    if not books or len(set(books)) != len(books) or not set(books).issubset(BOOKS):
        raise ValueError("Select distinct books")
    if characters is not None and not characters.strip():
        raise ValueError("Enter one or more characters")
    pages, locations, checksums = {}, set(), set()
    by_book, rejected, reviewed = {}, [], Counter()

    def records():
        for book in books:
            work, expected, checksum = BOOKS[book]
            path = cache / f"{book}.zip"
            receipt = dict(file=path.name, sha256=checksum, books={book: dict(work=work)})
            print(f"Checking CODH {book} ({expected} occurrences)", flush=True)
            if not path.is_file():
                raise FileNotFoundError(f"{path} not found. Supply the reviewed archive or use --download.")
            with NamedTemporaryFile(dir=cache, suffix=".json", delete=False) as handle:
                handle.write(json.dumps(dict(schema_version=2, archives=[receipt])).encode())
            try:
                provider = CODHKuzushijiProvider(handle.name, characters=set(characters) if characters else None)
            finally:
                Path(handle.name).unlink()
            counts = Counter()
            # Verify before opening the second handle for corrected pages.
            if sha256_file(path) != checksum:
                raise ValueError("Archive checksum mismatch")
            with zipfile.ZipFile(path) as archive:
                for record in provider.iter_records():
                    counts["rows"] += 1
                    metadata = record.metadata
                    if metadata["book_id"] != book or record.work != work:
                        raise ValueError("Unexpected work in CODH archive")
                    page = metadata["page"]
                    if (book, page) not in pages:
                        pages[book, page] = page_metadata(archive, book, page)
                    origin = pages[book, page]
                    x, y, width, height = metadata["source_bbox"]
                    # This pinned annotation extends five pixels past its page.
                    # Quarantine the exact row, retaining the original evidence.
                    if (record.variant["id"] == "codh:v2:200003076_00027_2:C0017:2035:2368" and
                            (width, height) == (129, 122) and origin["page_size"] == [2159, 3158]):
                        counts["rejected"] += 1
                        reviewed["outside-page"] += 1
                        rejected.append(dict(id=record.variant["id"], character=record.character, book=book,
                                             page=page, source_bbox=metadata["source_bbox"], reason="outside-page",
                                             original_crop_checksum=metadata["asset_sha256"], **origin))
                        continue
                    if x + width > origin["page_size"][0] or y + height > origin["page_size"][1]:
                        raise ValueError(f"Invalid source position for {record.variant['id']}")
                    location = (book, page, x, y, width, height)
                    png, quality = ink_mask(record.asset_bytes, (width, height))
                    digest = hashlib.sha256(png).digest() if png else None
                    reason = None
                    if location in locations:
                        reason = "duplicate-location"
                    elif not png:
                        reason = quality
                    elif digest in checksums:
                        reason = "duplicate-mask"
                    if reason:
                        counts["rejected"] += 1
                        reviewed[reason] += 1
                        rejected.append(dict(id=record.variant["id"], character=record.character,
                                             book=book, page=page, source_bbox=metadata["source_bbox"],
                                             reason=reason, original_crop_checksum=metadata["asset_sha256"]))
                        continue
                    locations.add(location)
                    checksums.add(digest)
                    counts["accepted"] += 1
                    metadata.update(origin, archive_url=archive_url(book), processing="ink-mask",
                                    original_crop_checksum=metadata.pop("asset_sha256"),
                                    quality=quality, review_status="automated")
                    yield make_glyph(record, png=png, changes=CHANGES)
            if characters:
                counts["filtered"] = expected - counts["rows"]
            elif counts["rows"] != expected:
                raise ValueError(f"Unexpected number of source occurrences for {book}")
            by_book[book] = dict(work=work, archive_url=archive_url(book), sha256=checksum, **counts)

    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent) as stage:
        result = Path(stage) / "result"
        index = write_pack(result / "pack", records(), pack_id="codh-kuzushiji", name="CODH くずし字",
                           source="NIJL / CODH · 日本古典籍くずし字データセット", version="v2-ink1")
        report = dict(books=by_book, characters_filter=characters, count=index["count"],
                      characters=index["characters"], pages=len(pages), chunks=len(index["chunks"]),
                      bytes=sum(entry["bytes"] for entry in index["chunks"]),
                      index_sha256=sha256_file(result / "pack/index.json"),
                      license=CODH_LICENSE, attribution=CODH_ATTRIBUTION, changes=CHANGES,
                      rejections=reviewed, rejected=rejected)
        (result / "audit.json").write_bytes((json.dumps(report, ensure_ascii=False, indent=2) + "\n").encode())
        (result / "CC-BY-SA-4.0.txt").write_bytes(
            (ROOT / "third_party/japanese/codh/CC-BY-SA-4.0.txt").read_bytes())
        result.rename(output)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path, help="New output directory")
    parser.add_argument("--cache", type=Path, default=ROOT / "data/imports/codh")
    parser.add_argument("--download", action="store_true", help="Fetch pinned archives from CODH")
    parser.add_argument("--book", choices=BOOKS, action="append", help="Repeat for multiple books")
    parser.add_argument("--characters", help="Select exact upstream Unicode scalars")
    args = parser.parse_args()
    books = args.book or list(BOOKS)
    if args.download:
        from import_codh import download
        for book in books:
            download(archive_url(book), BOOKS[book][2], args.cache / f"{book}.zip")
    report = build(args.cache, args.output, books, args.characters)
    print(json.dumps({k: v for k, v in report.items() if k != "rejected"}, indent=2))


if __name__ == "__main__":
    main()
