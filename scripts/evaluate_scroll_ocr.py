"""Compare Chinese profiles on reference crops and on scroll proposals from a built web app."""
import argparse
from base64 import b64decode
from hashlib import sha256
import json
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

from PIL import Image
from playwright.sync_api import expect, sync_playwright

from evaluate_historical_ocr import FIXTURES, ROOT, encode, evaluate, page_samples
from test_historical_page_browser import overlap

PROFILES = ("ppocr_zh", "ppocr_ink_zh", "ppv5_srv_zh")


def matches(truth, proposals):
    """Descending IoU, each source glyph and each proposal used at most once."""
    pairs = [(overlap(rect, box), i, j) for i, rect in enumerate(truth) for j, box in enumerate(proposals)]
    used = set()
    assignments = {}
    for score, i, j in sorted(pairs, reverse=True):
        if score < .5:
            break
        if i not in assignments and j not in used:
            assignments[i] = (j, round(score, 5))
            used.add(j)
    return assignments


def locate(browser, url, path, size):
    page = browser.new_page(locale="zh-CN", viewport={"width": 1360, "height": 960}, service_workers="block")
    page.route("**/*", lambda r: r.continue_() if r.request.url.startswith((url, "data:")) else r.abort())
    page.goto(url)
    page.get_by_role("button", name="素材", exact=True).click()
    page.get_by_label("原图", exact=True).set_input_files(path)
    width, height = size

    def read():
        ratios = page.locator(".scan-box").evaluate_all("""(items) => items.map(item =>
          ['left', 'top', 'width', 'height'].map(key => parseFloat(item.style[key])))""")
        boxes = [[round(v * n / 100) for v, n in zip(row, (width, height, width, height), strict=True)]
                 for row in ratios]
        assert all(x >= 0 and y >= 0 and w > 0 and h > 0 and x+w <= width and y+h <= height
                   for x, y, w, h in boxes)
        return boxes

    page.get_by_role("button", name="古籍与拓片定位").click()
    expect(page.locator("form > [role=status]")).to_contain_text("局部对比候选")
    old = read()
    page.get_by_role("button", name="长卷分栏定位").click()
    if "未找到候选" in page.locator("form > [role=status]").inner_text():
        page.close()
        return old, []
    sections = page.get_by_label("长卷分段")
    batches = [read()]
    if sections.count():
        # Exercise a real draft across section changes. Nothing is saved or sent to OCR here.
        page.get_by_label("确认文字").fill("文")
        for i in range(1, sections.locator("option").count()):
            sections.select_option(str(i))
            expect(page.get_by_label("确认文字")).to_have_value("")
            batches.append(read())
        sections.select_option("0")
        page.get_by_label("选择切框").select_option(index=1)
        expect(page.get_by_label("确认文字")).to_have_value("文")
        page.once("dialog", lambda dialog: dialog.dismiss())
        page.get_by_role("button", name="长卷分栏定位").click()
        expect(page.get_by_label("确认文字")).to_have_value("文")
    assert all(0 < len(batch) <= 100 for batch in batches)
    page.close()
    return old, batches


def assess(browser, args, key, seen):
    manifest = FIXTURES / f"{key}-manifest.json"
    meta = json.loads(manifest.read_bytes())
    path = (FIXTURES if key == "wang-epitaph" else ROOT / "work") / meta["image"]
    if key == "hanshi":
        path = args.hanshi
        if args.fetch_hanshi and not path.exists():
            request = Request(meta["image_uri"], headers={"User-Agent": "Calligra (https://github.com/styayur/calligra)"})
            with urlopen(request, timeout=60) as response:
                data = response.read(100507)
            if sha256(data).hexdigest() != meta["sha256"]:
                raise ValueError("Unexpected Hanshi download")
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("xb") as out:
                out.write(data)
    samples = list(page_samples(manifest, path))
    if meta["source_dimensions"] != meta["fixture_dimensions"]:
        raise ValueError("Scroll evaluation expects native pixels")
    fingerprints = {sha256(b64decode(png)).hexdigest() for _, _, png in samples}
    if meta["sha256"] in seen or fingerprints & seen:
        raise ValueError("Repeated Chinese source image or encoded reference crop")
    seen.update(fingerprints)
    seen.add(meta["sha256"])
    record = {"image_sha256": meta["sha256"], "manifest_sha256": sha256(manifest.read_bytes()).hexdigest(),
              "source": meta["image_uri"], "labels": len(samples), "reference": {}}
    proposed = []
    if key in ("lanting", "hanshi"):
        truth = [row["source_bbox"] for row in meta["labels"]]
        old, batches = locate(browser, args.url, path, meta["source_dimensions"])
        boxes = [box for batch in batches for box in batch]
        paired = matches(truth, boxes)
        record["local_contrast"] = {"count": len(old), "matched": len(matches(truth, old))}
        record["scroll"] = {"batch_sizes": list(map(len, batches)), "boxes": boxes, "matches": paired,
                            "matched": len(paired), "missed": len(truth) - len(paired),
                            "first_50_matched": len(matches(truth, boxes[:50])), "on_matched": {}}
        print(key, len(boxes), "proposals,", len(paired), "matched,", len(truth) - len(paired), "missed", flush=True)
        with Image.open(path) as image:
            for i, (j, _) in sorted(paired.items()):
                x, y, w, h = boxes[j]
                proposed.append((samples[i][0], samples[i][1], encode(image.crop((x, y, x+w, y+h)))))
    for profile in args.profiles:
        for kind, group in [("reference", samples), ("matched", proposed)]:
            if not group:
                continue
            result = evaluate(group, profile, args.models)
            target = record["reference"] if kind == "reference" else record["scroll"]["on_matched"]
            target[profile] = result
            print(key, profile, kind, result["correct"], "exact,", result["wrong"], "wrong,",
                  result["abstentions"], "abstained", flush=True)
    return record


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", required=True)
    parser.add_argument("--models", required=True, type=Path)
    parser.add_argument("--profiles", nargs="+", choices=PROFILES, default=PROFILES)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--hanshi", type=Path, default=ROOT / "work/v12/ocr/hanshi.jpg")
    parser.add_argument("--fetch-hanshi", action="store_true")
    args = parser.parse_args()
    target = urlsplit(args.url)
    if target.scheme != "http" or target.hostname != "127.0.0.1":
        parser.error("Use a local web build on http://127.0.0.1")
    seen = set()
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        report = {key: assess(browser, args, key, seen) for key in ("wang-epitaph", "snow", "lanting", "hanshi")}
        browser.close()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
