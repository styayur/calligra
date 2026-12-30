"""Score isolated historical crops through the same engine as the local Companion."""
import argparse
import base64
import csv
from hashlib import file_digest, sha256
import io
import json
from pathlib import Path
import sys
import zipfile

from visual_raster import raster

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests/fixtures/historical-page"
sys.path.insert(0, str(ROOT / "apps/api"))
from app.services.extraction_ocr import recognize_glyphs


def encode(image):
    h, w = image.shape[:2]
    if max(w, h) > 384:
        scale = 384 / max(w, h)
        image = raster.resize(image, max(1, round(w * scale)), max(1, round(h * scale)), kernel="cubic")
    return base64.b64encode(raster.png(image)).decode("ascii")


def page_samples(manifest, source=None):
    data = json.loads(manifest.read_bytes())
    path = source or manifest.with_name(data["image"])
    with path.open("rb") as handle:
        if file_digest(handle, "sha256").hexdigest() != data["sha256"]:
            raise ValueError(f"Fixture checksum mismatch: {manifest.name}")
    page = raster.decode(path.read_bytes())
    height, width = page.shape[:2]
    if (width, height) != tuple(data["fixture_dimensions"]):
        raise ValueError("Fixture dimensions mismatch")
    sx = width / data["source_dimensions"][0]
    sy = height / data["source_dimensions"][1]
    for label in data["labels"]:
        x, y, w, h = label["source_bbox"]
        left, top, right, bottom = round(x*sx), round(y*sy), round((x+w)*sx), round((y+h)*sy)
        if not (0 <= left < right <= width and 0 <= top < bottom <= height):
            raise ValueError("Invalid fixture bounds")
        yield f"{manifest.name}:{x},{y}", label["text"], encode(page[top:bottom, left:right])


def bundled_samples():
    public = ROOT / "apps/web/public"
    for row in json.loads((public / "japanese/glyphs.json").read_bytes()):
        path = (public / row["asset"]["url"]).resolve()
        if not path.is_relative_to(public) or sha256(path.read_bytes()).hexdigest() != row["asset"]["checksum"]:
            raise ValueError("Bundled CODH crop mismatch")
        yield row["id"], row["character"], encode(raster.decode(path.read_bytes()))


def book_samples(archive, checksum):
    """Deterministic sample drawn before consulting transcription, quality or model output."""
    book = archive.stem
    with archive.open("rb") as handle:
        if file_digest(handle, "sha256").hexdigest() != checksum:
            raise ValueError(f"CODH checksum mismatch: {book}")
    with zipfile.ZipFile(archive) as source:
        with source.open(f"{book}/{book}_coordinate.csv") as raw:
            rows = csv.DictReader(io.TextIOWrapper(raw, encoding="utf-8-sig"))
            population = [(f"{r['Image']}:{r['X']}:{r['Y']}:{r['Char ID']}", r) for r in rows]
        population.sort(key=lambda item: sha256(item[0].encode()).digest())
        if len(population) < 200:
            raise ValueError("Insufficient CODH samples")
        for key, row in population[:200]:
            name = f"{row['Unicode']}_{row['Image']}_X{int(row['X']):04d}_Y{int(row['Y']):04d}.jpg"
            with source.open(f"{book}/characters/{row['Unicode']}/{name}") as raw:
                crop = raster.decode(raw.read(raster.MAX_ASSET_BYTES + 1), ("JPEG",))
                yield key, chr(int(row["Unicode"][2:], 16)), encode(crop)


def evaluate(samples, language, directory):
    keys, labels, images = zip(*samples, strict=True)
    if len(set(keys)) != len(keys) or len(keys) > 200:
        raise ValueError("Expected 1–200 distinct source locations")
    result = recognize_glyphs(list(images), language, directory)
    rows = [{"source": key, "expected": label, **suggestion}
            for key, label, suggestion in zip(keys, labels, result.pop("suggestions"), strict=True)]
    correct = sum(row["suggestion"] == row["expected"] for row in rows)
    abstentions = sum(row["suggestion"] is None for row in rows)
    return dict(result, items=len(rows), correct=correct, wrong=len(rows)-correct-abstentions,
                abstentions=abstentions, manual_entry_or_correction=len(rows)-correct, per_glyph=rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--models", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--eonhae", required=True, type=Path)
    parser.add_argument("--korean-brush", type=Path, help="Pinned Kim Jeong-hui scan for a separate brush test")
    parser.add_argument("--codh", type=Path, help="Directory of the three pinned CODH ZIPs")
    parser.add_argument("--chinese", action="append", nargs=2, type=Path, metavar=("MANIFEST", "IMAGE"))
    args = parser.parse_args()
    groups = {
        "wang_epitaph": ("ppocr_zh", page_samples(FIXTURES / "wang-epitaph-manifest.json")),
        "eonhae": ("hanmun_ko", page_samples(FIXTURES / "eonhae-manifest.json", args.eonhae)),
        "diguchi_masks": ("koten_ja", bundled_samples()),
        "diguchi_page7": ("koten_ja", page_samples(FIXTURES / "diguchi-holdout-manifest.json")),
    }
    if args.korean_brush:
        groups["korean_brush"] = ("hanmun_ko", page_samples(FIXTURES / "korean-brush-manifest.json", args.korean_brush))
    for index, (manifest, image) in enumerate(args.chinese or []):
        groups[f"chinese_{index}"] = ("ppocr_zh", page_samples(manifest, image))
    if args.codh:
        from build_codh_pack import BOOKS
        # Preserve the original three-book sampling frame as the corpus grows.
        for book in ("200003803", "200014740", "200015779"):
            digest = BOOKS[book][2]
            groups[book] = ("koten_ja", book_samples(args.codh / f"{book}.zip", digest))
    results = {}
    for name, (language, samples) in groups.items():
        score = evaluate(samples, language, args.models)
        results[name] = score
        print(f"{name}: {score['correct']}/{score['items']} exact, {score['wrong']} wrong, "
              f"{score['abstentions']} abstentions", flush=True)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(results, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
