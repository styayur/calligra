"""Exercise visual analysis, local glyph packs, composition and scroll export."""
import argparse
from base64 import b64decode, b64encode
from hashlib import sha256
from io import BytesIO
import json
from statistics import mean, pstdev
import time
import zipfile
from pathlib import Path
from PIL import Image
from playwright.sync_api import sync_playwright, expect

PUBLIC = Path(__file__).resolve().parents[1] / 'apps/web/public'


def codh_mask(checksum):
    assert len(checksum) == 64 and all(c in '0123456789abcdef' for c in checksum)
    return (PUBLIC / 'japanese/assets' / f'{checksum}.png').read_bytes()


def measure_placement(manifest):
    """Compare identical selections at full source resolution, independent of the 64 px worker."""
    slots = manifest['pages'][0]['slots']
    assert manifest['options']['vertical'] and all(slot['glyph'] for slot in slots)
    pitch_x = 704 / manifest['options']['columns']
    pitch_y = 980 / manifest['options']['rows']
    size = min(pitch_x, pitch_y)
    midpoint = (max(s['column'] for s in slots) + min(s['column'] for s in slots)) / 2
    masks = {}
    for key in {s['glyph'] for s in slots}:
        source = manifest['glyphs'][key]
        asset = source['asset']
        if source['provenance']['type'] == 'font':
            data = b64decode(asset['url'].split(',')[1])
        else:
            assert source['source']['dataset'] == 'CODH Kuzushiji'
            data = codh_mask(asset['checksum'])
        assert sha256(data).hexdigest() == asset['checksum']
        alpha = Image.open(BytesIO(data)).getchannel('A')
        width, height = alpha.size
        assert (width, height) == (asset['width'], asset['height'])
        mass = sum(alpha.tobytes())
        centroid = sum((i % width + .5) * value for i, value in enumerate(alpha.tobytes())) / mass
        _, top, _, bottom = alpha.point(lambda value: 255 if value >= 64 else 0).getbbox()
        masks[key] = (width, height, mass, centroid - width / 2, top - height / 2, bottom - height / 2)

    def evaluate(optical):
        offsets, gaps, areas = [], [], []
        previous = None
        for slot in slots:
            w, h, mass, dx, top, bottom = masks[slot['glyph']]
            center = 400 + (slot['column'] - midpoint) * pitch_x
            if optical:
                position = slot['position']
                x, y, scale = position['x'], position['y'], position['scaleX']
                assert scale == position['scaleY'] and position['rotation'] == 0
                assert abs(x - center) + scale * w / 2 < pitch_x / 2
                assert 50 <= y - h * scale / 2 < y + h * scale / 2 <= 1030
            else:
                x, y, scale = center, slot['row'] * pitch_y, .86 * size / max(w, h)
            offsets.append(abs(x + dx * scale - center))
            areas.append(mass * scale ** 2)
            if slot['row']:
                gaps.append(y + top * scale - previous)
            previous = y + bottom * scale
        assert min(gaps) > 0
        return {'meanAxisOffsetPx': round(mean(offsets), 3), 'gapStdDevPx': round(pstdev(gaps), 3),
                'inkAreaCV': round(pstdev(areas) / mean(areas), 4)}

    grid, adjusted = evaluate(False), evaluate(True)
    assert all(adjusted[key] < grid[key] for key in grid), (adjusted, grid)
    return {'positions': len(slots), 'distinctMasks': len(masks), 'grid': grid, 'adjusted': adjusted}


def exercise_pack_composition(page):
    sample = json.loads((PUBLIC / 'japanese/glyphs.json').read_text(encoding='utf-8'))
    occurrences = [g for g in sample if g['character'] == 'あ']
    assert len(occurrences) == 3
    for item in occurrences:
        asset = item['asset']
        data = codh_mask(asset['checksum'])
        assert sha256(data).hexdigest() == asset['checksum']
        asset['url'] = 'data:image/png;base64,' + b64encode(data).decode()
    pack = {'id': 'codh-variation', 'name': 'CODH variants', 'version': 'v2', 'schema_version': 1,
            'source': occurrences[0]['source']['source_uri'], 'glyphs': occurrences}
    page.get_by_role('button', name='素材', exact=True).click()
    page.get_by_text('可选字库', exact=True).click()
    page.get_by_label('已核实分包来源与许可').check()
    page.get_by_label('安装本机字库分包').set_input_files({
        'name': 'codh.json', 'mimeType': 'application/json', 'buffer': json.dumps(pack).encode(),
    })
    expect(page.get_by_text('CODH variants · v2 · 3 字形')).to_be_visible()
    page.get_by_role('button', name='集字工作台', exact=True).click()
    composer = page.locator('.composer')
    composer.get_by_label('集字模式', exact=True).select_option('Japanese')
    composer.get_by_label('字形来源', exact=True).select_option('pack:CODH variants')
    composer.get_by_label('集字内容', exact=True).fill('あああ')
    previous = None
    for _ in range(2):
        composer.get_by_role('button', name='生成作品', exact=True).click()
        expect(composer.locator('.feedback')).to_contain_text('已排入 3 字')
        with page.expect_download() as event:
            page.get_by_role('button', name='保存项目', exact=True).click()
        project = json.loads(Path(event.value.path()).read_text(encoding='utf-8'))
        assert all(g['metadata']['pack_id'] == pack['id'] for g in project['glyphs'])
        chosen = [g['asset']['checksum'] for g in project['glyphs']]
        assert set(chosen) == {g['asset']['checksum'] for g in occurrences}, chosen
        assert previous is None or previous == chosen
        previous = chosen


parser=argparse.ArgumentParser()
parser.add_argument('--url',default='http://127.0.0.1:5186')
parser.add_argument('--channel',default=None)
parser.add_argument('--built',action='store_true',help='Test a production bundle without development module imports')
args=parser.parse_args()
out=Path(__file__).resolve().parents[1]/'work'
out.mkdir(exist_ok=True)
with sync_playwright() as p:
    browser=p.chromium.launch(headless=True,channel=args.channel)
    page=browser.new_page(locale='zh-CN', viewport={'width':1440,'height':1000},accept_downloads=True)
    errors=[]
    page.on('pageerror',lambda e:errors.append(str(e)))
    page.goto(args.url);page.wait_for_load_state('networkidle')
    page.get_by_label('集字内容',exact=True).fill('明月松间照清泉石上流')
    page.get_by_role('button',name='生成作品',exact=True).click()
    expect(page.locator('.composer .feedback')).to_contain_text('已排入 10 字',timeout=60000)
    page.get_by_role('button',name='选择第1字明',exact=True).click()
    page.get_by_text('字形分析', exact=True).click()
    expect(page.locator('.visual-readout .profile-values')).to_be_visible(timeout=60000)
    page.get_by_label('按协调度排序').check()
    expect(page.locator('.difference-row')).to_have_count(11)
    page.get_by_role('button',name='替换为Ma Shan Zheng',exact=True).hover()
    expect(page.locator('.context-preview')).to_contain_text('Ma Shan Zheng')
    page.screenshot(path=str(out/'visual-profile.png'))
    before=None if args.built else page.evaluate("async()=>({... (await import(performance.getEntriesByType('resource').find(e=>e.name.includes('/src/lib/featureCache.ts')).name)).featureStats})")
    page.get_by_role('button',name='替换为Ma Shan Zheng',exact=True).click()
    expect(page.locator('.visual-readout .profile-values')).to_be_visible()
    after=None if args.built else page.evaluate("async()=>({... (await import(performance.getEntriesByType('resource').find(e=>e.name.includes('/src/lib/featureCache.ts')).name)).featureStats})")
    if not args.built:
        assert before['computed']==after['computed'],'replacement should reuse candidate feature cache'
    page.get_by_role('button',name='关闭字形调整').click()
    page.get_by_role('button',name='作品协调度 分析',exact=True).click()
    expect(page.locator('.work-harmony')).to_contain_text('已分析 10/10',timeout=60000)
    # Source feature disk cache survives reload.
    page.reload();page.wait_for_load_state('networkidle')
    page.get_by_role('button',name='选择第1字明',exact=True).click()
    page.get_by_text('字形分析', exact=True).click()
    expect(page.locator('.visual-readout .profile-values')).to_be_visible(timeout=60000)
    disk=None if args.built else page.evaluate("async()=>({... (await import(performance.getEntriesByType('resource').find(e=>e.name.includes('/src/lib/featureCache.ts')).name)).featureStats})")
    if not args.built:
        assert disk['diskHits']>0,disk
    else:
        stored=page.evaluate("() => new Promise((resolve,reject)=>{const r=indexedDB.open('calligraphy-features',1);r.onerror=()=>reject(r.error);r.onsuccess=()=>{const db=r.result;const q=db.transaction('profiles').objectStore('profiles').count();q.onsuccess=()=>{resolve(q.result);db.close()}}})")
        assert stored>0,'production features must persist in IndexedDB'
    page.get_by_role('button',name='关闭字形调整').click()
    page.get_by_label('集字内容',exact=True).fill('明月松间照清泉石上流'*100)
    started=time.monotonic();page.get_by_role('button',name='生成作品',exact=True).click()
    expect(page.locator('.composer .feedback')).to_contain_text('已排入 1000 字',timeout=120000)
    workbench_seconds=time.monotonic()-started
    assert page.locator('.character-strip button').count()<60,'character strip must be virtual'
    page.locator('.character-strip > .panel-scroll').evaluate('(e)=>e.scrollLeft=e.scrollWidth')
    expect(page.get_by_role('button',name='选择第1000字流',exact=True)).to_be_visible()
    page.screenshot(path=str(out/'studio-1000.png'))
    page.get_by_label('集字内容',exact=True).fill('山'*1001)
    expect(page.get_by_role('button',name='生成作品',exact=True)).to_be_disabled()
    page.get_by_role('button',name='长卷模式',exact=True).click()
    page.get_by_label('长卷内容',exact=True).fill('明月松间照清泉石上流'*103+'😀')
    started=time.monotonic();page.get_by_role('button',name='自动生成长卷',exact=True).click()
    expect(page.locator('.roll-controls .feedback')).to_contain_text('已生成 1031 字 / 11 页',timeout=120000)
    roll_seconds=time.monotonic()-started
    expect(page.locator('.roll-controls .feedback')).to_contain_text('缺字 1 处')
    assert page.locator('.roll-page').count()<=4
    page.screenshot(path=str(out/'long-roll.png'))
    page.locator('.roll-preview').evaluate('(e)=>e.scrollTop=e.scrollHeight')
    expect(page.get_by_label('长卷第 11 页',exact=True)).to_be_visible()
    assert page.locator('.roll-page').count()<=4
    with page.expect_download(timeout=120000) as download:
        page.get_by_role('button',name='批量导出 ZIP',exact=True).click()
    path=out/'roll-export.zip';download.value.save_as(path)
    with zipfile.ZipFile(path) as z:
        assert z.testzip() is None
        assert len([n for n in z.namelist() if n.endswith('.png')])==11
        manifest=json.loads(z.read('manifest.json'))
        assert sum(len(p['slots']) for p in manifest['pages'])==1031
        assert manifest['missing']==[{'character':'😀','positions':[1031]}]
        selected=[s['glyph'] for p in manifest['pages'] for s in p['slots'] if s['character']=='明']
        assert len(set(selected))>1,'repeat variation should choose multiple available candidates'
        import io
        im=Image.open(io.BytesIO(z.read('pages/0001.png')))
        assert im.size==(800,1100)
        assert len(im.convert('RGB').getcolors(800*1100))>1,'export must contain actual ink'
        placement = {'ChineseFonts': measure_placement(manifest)}
    # Cancellation keeps completed result.
    page.get_by_label('长卷内容',exact=True).fill('山'*10000)
    page.get_by_role('button',name='自动生成长卷',exact=True).click()
    page.get_by_role('button',name='取消当前任务').click()
    expect(page.locator('.roll-controls .feedback')).to_contain_text('已取消',timeout=30000)
    expect(page.get_by_role('button',name='批量导出 ZIP')).to_be_enabled()
    page.set_viewport_size({'width':390,'height':844})
    page.screenshot(path=str(out/'long-roll-mobile.png'),full_page=True)
    assert page.evaluate('document.documentElement.scrollWidth <= window.innerWidth')
    page.set_viewport_size({'width':1440,'height':1000})
    roll = page.locator('.roll-controls')
    for tradition, source, text in [('Japanese', 'original', 'は水のににあのいのかかにはか書は国いああ'),
                                   ('Korean', 'fonts', '한글서예산과강하늘바람달빛물결마음고요')]:
        roll.get_by_label('集字模式',exact=True).select_option(tradition)
        roll.get_by_label('长卷字形来源').select_option(source)
        roll.get_by_label('长卷内容',exact=True).fill(text)
        roll.get_by_role('button',name='自动生成长卷',exact=True).click()
        expect(roll.locator('.feedback')).to_contain_text(f'已生成 {len(text)} 字 / 1 页',timeout=60_000)
        with page.expect_download() as download:
            roll.get_by_role('button',name='批量导出 ZIP',exact=True).click()
        download.value.save_as(out / f'roll-{tradition}.zip')
        with zipfile.ZipFile(download.value.path()) as z:
            manifest = json.loads(z.read('manifest.json'))
            assert not manifest['missing'] and manifest['text'] == text
            assert all(g['provenance']['type'] == ('font' if source == 'fonts' else 'original')
                       for g in manifest['glyphs'].values())
            if source == 'original':
                assert json.loads(z.read('attribution.json'))['artwork_license'] == 'CC-BY-SA-4.0'
            placement['CODH' if tradition == 'Japanese' else 'KoreanFonts'] = measure_placement(manifest)
            preview = page.locator('.roll-page canvas').first.evaluate("canvas => canvas.toDataURL()")
            assert Image.open(BytesIO(b64decode(preview.split(',')[1]))).tobytes() == Image.open(BytesIO(z.read('pages/0001.png'))).tobytes()
    exercise_pack_composition(page)
    assert not errors,errors
    report={'workbench1000Seconds':round(workbench_seconds,2),'roll1031Seconds':round(roll_seconds,2),
            'diskCache':disk,'consoleErrors':errors, 'placement': placement}
    (out/'visual-test-report.json').write_text(json.dumps(report,indent=2))
    print(json.dumps(report,ensure_ascii=False));browser.close()
