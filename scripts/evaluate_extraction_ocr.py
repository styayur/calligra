"""Measure OCR coverage and corrections on synthetic controls and the bundled CODH sample."""
import argparse
from base64 import b64encode
import json
from pathlib import Path
import sys

import numpy as np
from visual_raster import raster
from app.services.font_shaper import FontShaper

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "apps/api"))
from app.services.extraction_ocr import recognize_glyphs


def encode(image):
    bounds = raster.bounds(image[..., 3])
    if bounds:
        x, y, right, bottom = bounds
        image = image[y:bottom, x:right]
    h, w = image.shape[:2]
    if max(h, w) > 344:
        scale = 344 / max(h, w)
        image = raster.resize(image, max(1, round(w * scale)), max(1, round(h * scale)), kernel="cubic")
    pixels = image.astype(np.uint16)
    alpha = pixels[..., 3:]
    rgb = ((pixels[..., :3] * alpha + 255 * (255 - alpha) + 127) // 255).astype(np.uint8)
    padded = np.pad(rgb, ((20, 20), (20, 20), (0, 0)), constant_values=255)
    return b64encode(raster.png(padded)).decode()


def metrics(expected, receipt):
    predicted = receipt["suggestions"]
    recognized = sum(row["suggestion"] is not None for row in predicted)
    correct = sum(row["suggestion"] == character for row, character in zip(predicted, expected, strict=True))
    return {
        "engine": receipt["engine"], "language": receipt["language"], "model_sha256": receipt["model_sha256"],
        "items": len(expected), "suggestions": recognized, "correct": correct,
        "manual_review_or_correction": len(expected) - correct,
        "per_glyph": [{"expected": character, **row} for character, row in zip(expected, predicted, strict=True)],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tessdata", type=Path, required=True)
    parser.add_argument("--font", type=Path, required=True)
    parser.add_argument("--korean-font", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    def printed(text, font_path, model):
        font = FontShaper(font_path)
        crops = []
        for character in text:
            rendered = font.render(character, size=183)
            if rendered is None:
                raise ValueError(f"Missing control glyph: {character}")
            image = raster.decode(rendered[0])
            image[..., :3] = 0
            crops.append(encode(image))
        return metrics(text, recognize_glyphs(crops, model, args.tessdata))

    modern = printed("山水日月天地永春", args.font, "chi_tra")

    public = ROOT / "apps/web/public"
    rows = json.loads((public / "japanese/glyphs.json").read_text(encoding="utf-8"))
    crops = []
    for row in rows:
        glyph = raster.decode((public / row["asset"]["url"]).read_bytes())
        h, w = glyph.shape[:2]
        ratio = min(4, 344 / max(h, w))
        crops.append(encode(raster.resize(glyph, round(w * ratio), round(h * ratio))))
    historical = metrics([row["character"] for row in rows], recognize_glyphs(crops, "jpn", args.tessdata))
    historical["source"] = "CODH Kuzushiji / NIJL, DOI 10.20676/00000340, CC BY-SA 4.0"
    receipt = {"synthetic_chinese": modern, "historical_codh": historical}
    if args.korean_font:
        receipt["synthetic_korean"] = printed("한글날봄산물꽃달", args.korean_font, "kor")

    root = ROOT / "tests/fixtures/historical-page"
    holdout = json.loads((root / "diguchi-holdout-manifest.json").read_text(encoding="utf-8"))
    source = raster.decode((root / holdout["image"]).read_bytes())
    scale_x = source.shape[1] / holdout["source_dimensions"][0]
    scale_y = source.shape[0] / holdout["source_dimensions"][1]
    crops = []
    for item in holdout["labels"]:
        x, y, w, h = item["source_bbox"]
        crop = source[round(y * scale_y):round((y+h)*scale_y), round(x * scale_x):round((x+w)*scale_x)]
        crops.append(encode(crop))
    receipt["holdout_page_reviewed_crops"] = metrics(
        [item["text"] for item in holdout["labels"]], recognize_glyphs(crops, "jpn", args.tessdata))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(receipt, ensure_ascii=False, indent=2), encoding="utf-8")
    for key, values in receipt.items():
        print(f"{key}: {values['correct']}/{values['items']} correct, {values['suggestions']} suggestions")
    if not modern["correct"]:
        raise SystemExit("OCR yielded no correct labels on the synthetic controls")


if __name__ == "__main__":
    main()
