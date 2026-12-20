"""Exercise an optional review volume, pause, resume and verify the locator offline."""
import argparse
from hashlib import sha256
import json
from pathlib import Path

from playwright.sync_api import expect, sync_playwright


def exercise(page, url, folder):
    pack = folder / "pack"
    index = json.loads((pack / "index.json").read_bytes())
    name = index["name"]
    files = sorted(pack.glob("*.json"))
    first = json.loads((pack / index["chunks"][0]["file"]).read_bytes())["glyphs"][0]
    char = first["character"]
    page.goto(url, wait_until="networkidle", timeout=90000)
    page.get_by_role("button", name="素材", exact=True).click()
    page.get_by_text("可选字库", exact=True).click()
    page.get_by_label("已核实分包来源与许可").check()
    picker = page.get_by_label("安装本机字库分包")
    status = page.locator("form > [role=status]")
    page.context.set_offline(True)
    # Inject only the estimate. No storage is filled and existing data must survive.
    page.evaluate("navigator.storage.estimate = async () => ({quota: 4096, usage: 4095})")
    picker.set_input_files(files)
    expect(status).to_contain_text("本机存储空间不足", timeout=30000)
    expect(page.locator(".private-glyphs li").filter(has_text=name)).to_have_count(0)
    page.evaluate("delete navigator.storage.estimate")
    if len(index["chunks"]) > 3:
        picker.set_input_files(files)
        page.wait_for_function("document.querySelector('progress[aria-label=已安装分包]')?.value >= 1")
        page.get_by_role("button", name="暂停安装", exact=True).click()
        expect(status).to_contain_text("已暂停", timeout=30000)
    picker.set_input_files(files)
    item = page.locator(".private-glyphs li").filter(has_text=name)
    expect(item).to_contain_text(f'{index["count"]} 字形', timeout=180000)
    if len(index["chunks"]) > 3:
        expect(status).to_contain_text("已校验并跳过")
    expect(page.get_by_text("机器标注的研究包默认禁用", exact=False)).to_be_visible()
    item.get_by_role("button", name="启用", exact=True).click()
    expect(item.get_by_role("button", name="禁用", exact=True)).to_be_visible()
    page.get_by_role("button", name="集字工作台", exact=True).click()
    page.get_by_role("button", name="查字", exact=True).click()
    panel = page.locator(".glyph-browser")
    panel.get_by_label("集字模式", exact=True).select_option(first["source"]["writing_tradition"])
    panel.get_by_label("字库来源").select_option(name)
    page.get_by_label("搜索字形").fill(char)
    card = panel.locator(".glyph-result").filter(has=page.get_by_alt_text(char, exact=True)).first
    expect(card).to_contain_text("待校对")
    expect(card.locator("img")).to_have_attribute("alt", char)
    card.locator(".compare-glyph").click()
    location = panel.locator(".source-location").first
    location.locator("summary").click()
    # The editor may rank another occurrence of the same character first.
    label = location.inner_text()
    member = next(p for p in (folder / "pages").glob("*.jpg") if p.name in label)
    location.locator("input").set_input_files(member)
    expect(location.locator(":scope > canvas")).to_be_visible(timeout=15000)
    page.set_viewport_size({"width": 400, "height": 840})
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    return dict(pack=index["id"], count=index["count"], chunks=len(index["chunks"]),
                paused=len(index["chunks"]) > 3, enabled_by_user=True, offline=True,
                label=char, page=member.name, sha256=sha256(member.read_bytes()).hexdigest())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path, nargs="+")
    parser.add_argument("--url", default="http://127.0.0.1:5178/")
    args = parser.parse_args()
    with sync_playwright() as runtime:
        browser = runtime.chromium.launch()
        for volume in args.folder:
            tab = browser.new_page(locale="zh-CN", service_workers="block",
                                   viewport={"width": 1440, "height": 960})
            tab.set_default_timeout(30000)
            print(json.dumps(exercise(tab, args.url, volume), ensure_ascii=False), flush=True)
            tab.close()
        browser.close()
