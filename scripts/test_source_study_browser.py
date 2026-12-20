"""Exercise a verified local historical pack in a clean, offline browser."""
import argparse
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]


def exercise(page, url, folder, screenshot, regional):
    page.goto(url, wait_until="networkidle")
    page.get_by_role("button", name="素材", exact=True).click()
    page.get_by_text("可选字库", exact=True).click()
    page.get_by_label("已核实分包来源与许可").check()
    picker = page.get_by_label("安装本机字库分包")
    index, chunk = folder / "index.json", folder / "part-00001.json"
    page.context.set_offline(True)
    picker.set_input_files([index, chunk])
    expect(page.get_by_text("北魏王君墓誌碑額墨拓本 · 1 · 3 字形")).to_be_visible()
    picker.set_input_files([index, chunk])
    expect(page.locator("form > [role=status]")).to_contain_text("已校验并跳过 1")
    bad = chunk.read_bytes().replace(b"page", b"paGe", 1)
    assert bad != chunk.read_bytes()
    picker.set_input_files([dict(name=p.name, mimeType="application/json",
                                 buffer=bad if p == chunk else p.read_bytes()) for p in [index, chunk]])
    expect(page.locator("form > [role=status]")).to_contain_text("字库索引与分包不符")
    page.get_by_role("button", name="集字工作台", exact=True).click()
    page.get_by_role("button", name="查字", exact=True).click()
    search = page.get_by_label("搜索字形")
    search.fill("国")
    page.locator(".variant-links summary").click()
    page.locator(".variant-links").get_by_role("button", name="國", exact=True).first.click()
    expect(search).to_have_value("國")
    search.fill("君")
    browser = page.locator(".glyph-browser")
    browser.get_by_label("字库来源").select_option("北魏王君墓誌碑額墨拓本")
    result = browser.locator(".glyph-result")
    expect(result.locator("img[alt='君']")).to_have_count(1)
    result.locator(".compare-glyph").click()
    search.fill("墓")
    expect(result.locator("img[alt='墓']")).to_have_count(1)
    result.locator(".compare-glyph").click()
    study = browser.locator(".source-study")
    expect(study.locator("article")).to_have_count(2)
    spot = study.locator(".source-location").first
    spot.locator("summary").click()
    inputs = spot.locator("input")
    images = ROOT / "tests/fixtures/historical-page"
    inputs.set_input_files(images / "diguchi-00002-2.jpg")
    expect(spot.get_by_role("status")).to_contain_text("原图校验失败")
    inputs.set_input_files(images / "wang-epitaph-heading.jpg")
    expect(spot.locator(":scope > canvas")).to_be_visible()
    assert spot.locator(":scope > canvas").evaluate("""canvas => {
        const [r,g,b] = canvas.getContext('2d').getImageData(259, 260, 1, 1).data
        return r > 180 && g < 100 && b < 80
    }""")
    spot.get_by_role("button", name="放大原图").click()
    expect(spot.get_by_role("dialog")).to_be_visible()
    page.keyboard.press("Escape")
    if screenshot:
        screenshot.parent.mkdir(exist_ok=True, parents=True)
        study.screenshot(path=screenshot)
    if regional:
        page.get_by_role("button", name="素材", exact=True).click()
        page.get_by_text("可选字库", exact=True).click()
        page.get_by_label("已核实分包来源与许可").check()
        picker.set_input_files(sorted((regional / "korean-brush").glob("*.json")))
        expect(page.get_by_text("실사구시잠(實事求是箴) · 1 · 37 字形")).to_be_visible(timeout=15_000)
        page.get_by_role("button", name="集字工作台", exact=True).click()
        page.get_by_role("button", name="查字", exact=True).click()
        browser.get_by_label("集字模式", exact=True).select_option("Korean")
        browser.get_by_label("字库来源").select_option("실사구시잠(實事求是箴)")
        search.fill("山")
        expect(result.locator("img[alt='山']")).to_have_count(1)
        result.locator(".compare-glyph").click()
        brush = study.locator("article").filter(has_text="김정희")
        brush.locator("summary").click()
        brush.locator("input").set_input_files(regional / "korean-brush-locator.png")
        expect(brush.locator(".source-location > canvas")).to_be_visible()
        brush.get_by_role("button", name="放大原图").click()
        expect(brush.get_by_role("dialog")).to_be_visible()
        if screenshot:
            page.screenshot(path=screenshot.with_name("brush-location.png"))
        page.keyboard.press("Escape")
    page.set_viewport_size({"width": 400, "height": 840})
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default="http://127.0.0.1:5178")
    parser.add_argument("--folder", type=Path, default=ROOT / "work/regional/wang-epitaph")
    parser.add_argument("--screenshot", type=Path)
    parser.add_argument("--regional", type=Path, help="Also check a local Korean brush pack and its locator")
    args = parser.parse_args()
    with sync_playwright() as runtime:
        browser = runtime.chromium.launch()
        page = browser.new_page(locale="zh-CN", viewport={"width": 1440, "height": 960})
        exercise(page, args.url, args.folder, args.screenshot, args.regional)
        browser.close()
    print("PASS offline pack install, tamper rejection, Unihan navigation, comparison, source coordinates and mobile width")
