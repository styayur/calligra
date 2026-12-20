"""Exercise installed historical OCR models and manual review through a built web app."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from urllib.parse import urlsplit

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests/fixtures/historical-page"


def exercise(browser, url, code, scan, fixture, tradition, profile, indices):
    data = json.loads((FIXTURES / fixture).read_bytes())
    assert sha256(scan.read_bytes()).hexdigest() == data["sha256"]
    sx, sy = [n / d for n, d in zip(data["fixture_dimensions"], data["source_dimensions"], strict=True)]
    page = browser.new_page(locale="zh-CN", viewport={"width": 1360, "height": 960})
    page.goto(url)
    page.get_by_role("button", name="素材", exact=True).click()
    page.get_by_label("原图", exact=True).set_input_files(scan)
    page.get_by_label("传统", exact=True).select_option(tradition)
    page.get_by_label("图像处理").select_option("original")
    labels = [data["labels"][i] for i in indices]
    for index, label in enumerate(labels):
        if index:
            page.get_by_role("button", name="新增切框").click()
        x, y, w, h = label["source_bbox"]
        box = (round(x*sx), round(y*sy), round((x+w)*sx) - round(x*sx), round((y+h)*sy) - round(y*sy))
        for field, value in zip(("左 (px)", "上 (px)", "宽 (px)", "高 (px)"), box, strict=True):
            page.get_by_label(field, exact=True).fill(str(value))
    page.get_by_text("实验性识别建议（可选）", exact=True).click()
    page.get_by_label("连接码", exact=True).fill(code)
    page.get_by_role("button", name="连接 Companion", exact=True).click()
    material = page.get_by_label("素材类型", exact=True)
    expect(material).to_have_value("historical")
    recognize = page.get_by_role("button", name="实验识别待校对字")
    material.select_option("rubbing")
    expect(recognize).to_be_disabled()
    material.select_option("historical")
    if profile in ("ppocr_ink_zh", "ppv5_srv_zh"):
        page.get_by_label("识别模型").select_option(profile)
    expect(recognize).to_be_enabled()
    with page.expect_response("**/api/workbench/scan-recognition", timeout=60000) as response:
        recognize.click()
    receipt = response.value.json()
    assert receipt["language"] == profile and len(receipt["suggestions"]) == len(labels)
    expect(page.locator(".private-glyphs li")).to_have_count(0)
    text = page.get_by_label("确认文字")
    advanced = False
    for index, label in enumerate(labels):
        if index and not advanced:
            page.get_by_role("button", name="下一个待校对字").click()
        advanced = False
        expect(text).to_have_value("")
        predicted = receipt["suggestions"][index]["suggestion"]
        if profile in ("ppocr_ink_zh", "ppv5_srv_zh") and index + 1 < len(labels):
            if label["text"] == predicted:
                page.get_by_role("button", name="采用并继续").click()
            else:
                text.fill(label["text"])
                text.press("Enter")
            advanced = True
            expect(page.locator(".private-glyphs li")).to_have_count(0)
            continue
        if predicted is not None:
            page.get_by_role("button", name="采用建议").click()
            expect(text).to_have_value(predicted)
        if label["text"] != predicted:
            text.fill(label["text"])
    expect(recognize).to_be_disabled()
    page.get_by_role("button", name="保存确认字形").click()
    expect(page.locator(".private-glyphs li")).to_have_count(len(labels))
    page.reload()
    page.get_by_role("button", name="素材", exact=True).click()
    expect(page.locator(".private-glyphs li")).to_have_count(len(labels))
    rows = page.evaluate("""() => new Promise((resolve, reject) => {
        const open = indexedDB.open('calligra-private-library', 2)
        open.onerror = () => reject(open.error)
        open.onsuccess = () => {
            const request = open.result.transaction('glyphs').objectStore('glyphs').getAll()
            request.onerror = () => reject(request.error)
            request.onsuccess = () => resolve(request.result)
        }
    })""")
    for index, label in enumerate(labels):
        glyph = next(row for row in rows if row["character"] == label["text"])
        assert glyph["source"]["source_checksum"] == data["sha256"]
        recognition = glyph["metadata"]["recognition"]
        for key in ("language", "model_sha256", "alphabet_sha256", "engine"):
            assert recognition[key] == receipt[key]
        predicted = receipt["suggestions"][index]["suggestion"]
        assert recognition["suggestion"] == predicted and recognition["corrected"] == (predicted != label["text"])
    hits = sum(row["suggestion"] == label["text"] for row, label in zip(receipt["suggestions"], labels, strict=True))
    assert hits > 0
    print(f"{profile}: {hits}/{len(labels)} matching suggestions, {len(rows)} confirmed and reopened")
    page.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", required=True)
    parser.add_argument("--models", type=Path, required=True)
    parser.add_argument("--eonhae", type=Path, required=True)
    parser.add_argument("--snow", type=Path, required=True)
    parser.add_argument("--brush", action="store_true", help="Also test both optional Chinese brush profiles")
    args = parser.parse_args()
    target = urlsplit(args.url)
    if target.scheme != "http" or target.hostname != "127.0.0.1":
        parser.error("Use the local built app at http://127.0.0.1")
    process = subprocess.Popen([sys.executable, str(ROOT / "apps/api/launch_companion.py"),
                                "--port", "0", "--origin", f"http://{target.netloc}", "--ocr-model-dir", str(args.models)],
                               stdout=subprocess.PIPE, text=True)
    try:
        assert process.stdout.readline().startswith("CALLIGRA_READY ")
        code = process.stdout.readline().strip().removeprefix("Calligra connection code: ")
        with sync_playwright() as driver:
            browser = driver.chromium.launch()
            exercise(browser, args.url, code, FIXTURES / "diguchi-00007-1.jpg", "diguchi-holdout-manifest.json",
                     "Japanese", "koten_ja", (0, 1))
            exercise(browser, args.url, code, args.eonhae, "eonhae-manifest.json",
                     "Korean", "hanmun_ko", (0, 12, 16))
            exercise(browser, args.url, code, args.snow, "snow-manifest.json",
                     "Chinese", "ppocr_zh", (5, 8, 13))
            if args.brush:
                for profile in ("ppocr_ink_zh", "ppv5_srv_zh"):
                    exercise(browser, args.url, code, args.snow, "snow-manifest.json",
                             "Chinese", profile, (5, 13, 8, 1))
            browser.close()
    finally:
        process.terminate()
        process.wait(timeout=15)


if __name__ == "__main__":
    main()
