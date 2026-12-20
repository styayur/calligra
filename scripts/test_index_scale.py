"""Benchmark a synthetic key-only workload in Chromium. No historical images are counted."""
import argparse
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from playwright.sync_api import sync_playwright

from test_corpus_browser import BUILD, ROOT

BENCHMARK = """async (count) => {
  // Create the actual schema through library code. Use a throwaway profile and
  // minimal rows solely for measuring the two existing secondary indexes.
  await packedGlyphs('x')
  const db = await new Promise((resolve,reject) => {
    const req = indexedDB.open('calligra-private-library',2)
    req.onsuccess=()=>resolve(req.result)
    req.onerror=()=>reject(req.error)
  })
  function transaction(action) {
    return new Promise((resolve,reject)=>{
      const tx=db.transaction(['packs','packedGlyphs'],'readwrite')
      tx.oncomplete=resolve
      tx.onabort=()=>reject(tx.error)
      action(tx.objectStore('packs'),tx.objectStore('packedGlyphs'))
    })
  }
  const start = performance.now()
  for(let base=0;base<count;base+=2048) {
    await transaction((packs,items)=>{
      for(let i=base;i<Math.min(base+2048,count);i++) {
        const character=String.fromCodePoint(0x4e00+i%10000)
        items.add({id:'index-test-'+String(i).padStart(9,'0'),packId:'test-index',character,
                   source:{dataset:'Index probe',writing_tradition:'Chinese'},provenance:{type:'simulated'}})
      }
    })
  }
  const actual=await new Promise((resolve,reject)=>{
    const r=db.transaction('packedGlyphs').objectStore('packedGlyphs').index('packId').count('test-index')
    r.onsuccess=()=>resolve(r.result)
    r.onerror=()=>reject(r.error)
  })
  if(actual!==count) throw new Error('Wrong count')
  await transaction(packs=>packs.add({id:'test-index',name:'Index probe',count,enabled:true}))
  db.close()
  const buildMs=Math.round(performance.now()-start)
  const ms=[]
  for(let n=0;n<100;n++){
    const key=String.fromCodePoint(0x4e00+(n*997)%10000)
    const before=performance.now()
    const page=await packedGlyphs(key,{writing_tradition:'Chinese'},{limit:12})
    ms.push(performance.now()-before)
    if(page.length!==Math.min(12,count/10000)||page.some(g=>g.character!==key))throw Error('Wrong hits')
  }
  ms.sort((a,b)=>a-b)
  return {synthetic_metadata_only:true,rows:count,images:0,buildMs,lookups:ms.length,p50Ms:ms[49],p95Ms:ms[94]}
}"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rows", type=int, choices=(10000, 100000, 1000000), default=1000000)
    args = parser.parse_args()
    with TemporaryDirectory() as folder, sync_playwright() as pw:
        file = Path(folder) / "index.js"
        subprocess.run(["node", "-e", BUILD, str(file)], check=True, cwd=ROOT / "apps/web")
        browser = pw.chromium.launch()
        page = browser.new_page()
        page.route("**/*", lambda route: route.fulfill(content_type="text/html", body="<main></main>"))
        page.goto("http://127.0.0.1/")
        page.add_script_tag(path=file, type="module")
        page.wait_for_function("typeof packedGlyphs === 'function'")
        result = page.evaluate(BENCHMARK, args.rows)
        result["browser"] = browser.version
        print(json.dumps(result))
        browser.close()


if __name__ == "__main__":
    main()
