"""Exercise a generated pack in an isolated Chromium IndexedDB, without a server."""
import argparse
import json
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
BUILD = """
require('esbuild').buildSync({
  stdin: {
    contents: `
      import { readGlyphChunks } from './src/lib/glyphPacks'
      import { packedGlyphs, installGlyphPack, enableGlyphPack, committedChunk } from './src/lib/privateLibrary'
      Object.assign(window, {readGlyphChunks, packedGlyphs, installGlyphPack, enableGlyphPack, committedChunk})
    `,
    resolveDir: process.cwd(),
  },
  bundle: true, platform: 'browser', format: 'esm', external: ['module'], outfile: process.argv[1],
})
"""
INSTALL = """
async () => {
  let first, count = 0, chunks = 0
  const start = performance.now()
  const files = Array.from(document.querySelector('input').files)
  let reads = 0
  for (const file of files.filter(f => f.name !== 'index.json')) {
    const read = file.arrayBuffer.bind(file)
    file.arrayBuffer = () => { reads++; return read() }
    file.text = () => { throw Error('Unverified second file read') }
  }
  for await (const {pack, glyphs, digest} of readGlyphChunks(files)) {
    if (!first) first = {pack, glyphs}
    count = await installGlyphPack(pack, glyphs, digest)
    if (++chunks % 25 === 0) console.log(JSON.stringify({chunks, count}))
  }
  const elapsedMs = Math.round(performance.now() - start)
  const repeated = await installGlyphPack(first.pack, first.glyphs)
  let skipped = 0
  const recheck = performance.now()
  for await (const result of readGlyphChunks(files, {installed: committedChunk})) {
    if (!result.unchanged || result.glyphs.length || result.pack.count !== count) throw Error('Missing receipt')
    skipped++
  }
  const recheckMs = Math.round(performance.now() - recheck)
  if (reads !== 2 * chunks) throw Error('Expected one read per verification')
  const changed = files.map(file => file.name === 'index.json' ? file :
    new File([new Uint8Array([0]), file.slice(1)], file.name))
  let rejected = false
  try {
    const next = await readGlyphChunks(changed, {installed: committedChunk}).next()
    if (!next.done) throw Error('Accepted changed bytes')
  } catch (error) {
    if (error.message === 'Accepted changed bytes') throw error
    rejected = true
  }
  if (!rejected) throw Error('Missing digest rejection')
  const query = first.glyphs[0].character
  const needsReview = ['review-cn-012','review-kr-012','review-jcg-012'].includes(first.pack.id)
  if (needsReview) {
    if ((await packedGlyphs(query, {}, {limit: 1})).length) throw Error('Review pack enabled automatically')
    await enableGlyphPack(first.pack.id, true)
  }
  const policy = {writing_tradition: first.glyphs[0].source.writing_tradition}
  const times = []
  for (let i=0; i<50; i++) {
    const then = performance.now()
    const key = first.glyphs[i % first.glyphs.length].character
    const hits = await packedGlyphs(key, policy, {limit: 12})
    if (!hits.length || hits.some(g => g.character !== key)) throw Error('Invalid search')
    times.push(performance.now() - then)
  }
  times.sort((a,b)=>a-b)
  const selected = await packedGlyphs(query, policy, {limit: 12})
  if (selected.some(glyph => glyph.character !== query)) throw Error('Wrong character in search')
  const page = (await packedGlyphs(undefined, {}, {limit: 24})).length
  await enableGlyphPack(first.pack.id, false)
  const disabled = (await packedGlyphs(query, {}, {limit: 1})).length
  await enableGlyphPack(first.pack.id, true)
  const enabled = (await packedGlyphs(query, {}, {limit: 1})).length
  return {count, chunks, elapsedMs, repeated, skipped, recheckMs, needsReview, reads, rejected,
    lookupP50Ms: times[24], lookupP95Ms: times[47], selected: selected.length, page, disabled, enabled}
}
"""


def exercise(pack: Path):
    if not (pack / "index.json").is_file() or (pack / "index.json").stat().st_size > 2 * 1024**2:
        raise ValueError("Expected a pack folder with a bounded index.json")
    index = json.loads((pack / "index.json").read_bytes())
    with TemporaryDirectory() as stage, sync_playwright() as runner:
        script = Path(stage) / "test.js"
        subprocess.run(["node", "-e", BUILD, str(script)], cwd=ROOT / "apps/web", check=True)
        browser = runner.chromium.launch()
        page = browser.new_page()
        # A synthetic loopback origin provides WebCrypto and IndexedDB. No socket is opened.
        address = "http://127.0.0.1/"
        page.route("**/*", lambda route: route.fulfill(
            content_type="text/html", body="<input type=file multiple>"
        ) if route.request.url == address else route.abort())
        page.goto(address)
        page.add_script_tag(path=script, type="module")
        page.wait_for_function("typeof readGlyphChunks === 'function'")
        page.on("console", lambda msg: print(msg.text, flush=True))
        page.locator("input").set_input_files(sorted(pack.glob("*.json")), timeout=60_000)
        result = page.evaluate(INSTALL)
        result["browser"] = browser.version
        browser.close()
    assert result["count"] == result["repeated"] == index["count"]
    assert result["chunks"] == len(index["chunks"])
    assert result["skipped"] == result["chunks"]
    assert 0 < result["selected"] <= 12 and result["page"] == min(24, index["count"])
    assert result["disabled"] == 0 and result["enabled"] == 1
    print(json.dumps(result))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pack", type=Path)
    exercise(parser.parse_args().pack.resolve())
