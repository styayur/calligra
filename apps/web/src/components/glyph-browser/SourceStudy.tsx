import { useEffect, useRef, useState } from 'react'
import { uiText } from '../../i18n'
import { openScan, type Crop } from '../../lib/extraction'
import { sha256 } from '../../lib/fontShaper'
import { codepoints } from '../../lib/identity'
import { originalScan, PRIVATE_DATASET } from '../../lib/privateLibrary'
import type { Glyph } from '../../types'

export function VariantLinks({ query, search }: { query: string; search: (value: string) => void }) {
  const [relations, setRelations] = useState<Record<string, string>>({})
  useEffect(() => {
    let active = true
    setRelations({})
    if (/^\p{Script=Han}$/u.test(query)) void import('../../../../../samples/unihan.json').then(({ default: data }) => {
      const index: Record<string, Record<string, string>> = data.variants
      if (active) setRelations(index[query] || {})
    }).catch(() => undefined)
    return () => { active = false }
  }, [query])
  if (!Object.keys(relations).length) return null
  return <details className="advanced variant-links">
    <summary>{uiText("异体字检索")} · Unihan 18</summary>
    {Object.entries(relations).map(([property, values]) => <div key={property}>
      <a target="_blank" rel="noopener noreferrer" href={'https://www.unicode.org/reports/tr38/#' + property}>{property}</a>
      {[...values].map((value) => <button key={value} title={codepoints(value).join(' ')}
        onClick={() => search(value)}>{value}</button>)}
    </div>)}
  </details>
}

function location(glyph: Glyph): Crop | undefined {
  const raw = glyph.metadata?.source_bbox
  if (!raw || typeof raw !== 'object') return
  const { x, y, width, height } = Array.isArray(raw)
    ? { x: raw[0], y: raw[1], width: raw[2], height: raw[3] } : raw as Crop
  if ([x, y, width, height].every(Number.isSafeInteger) && x >= 0 && y >= 0 && width > 0 && height > 0)
    return { x, y, width, height }
}

export function SourceLocation({ glyph }: { glyph: Glyph }) {
  const box = location(glyph)
  const canvas = useRef<HTMLCanvasElement>(null)
  const dialog = useRef<HTMLDialogElement>(null)
  const [error, setError] = useState('')
  const [shown, setShown] = useState(false)
  const [loading, setLoading] = useState(false)
  if (!box) return null
  const { x, y, width, height } = box
  const page = glyph.metadata?.page
  const member = glyph.metadata?.page_member
  const local = glyph.source.dataset === PRIVATE_DATASET
  const display = async (selected?: File) => {
    setLoading(true)
    setError('')
    setShown(false)
    try {
      const digest = glyph.source.source_checksum
      const input = local && digest ? await originalScan(digest) : selected
      if (!input) throw new Error(uiText("当前设备没有这份原图"))
      const scan = await openScan(input instanceof File ? input : new File([input], 'scan'))
      const locator = !local && glyph.metadata?.locator_sha256
      const expected = local ? digest : locator || glyph.metadata?.page_sha256
      if (expected && await sha256(scan.bytes.buffer) !== expected) throw new Error(uiText("原图校验失败"))
      const size = locator && glyph.metadata?.page_size
      const [pageWidth, pageHeight] = Array.isArray(size) && size.length === 2 &&
        size.every((n) => Number.isSafeInteger(n) && n > 0) ? size : [scan.canvas.width, scan.canvas.height]
      if (x + width > pageWidth || y + height > pageHeight)
        throw new Error(uiText("切框必须在原图范围内"))
      const out = canvas.current
      if (!out) return
      const scale = Math.min(1, 1200 / Math.max(scan.canvas.width, scan.canvas.height))
      out.width = Math.round(scan.canvas.width * scale)
      out.height = Math.round(scan.canvas.height * scale)
      const ctx = out.getContext('2d')!
      ctx.scale(scale, scale)
      ctx.drawImage(scan.canvas, 0, 0)
      ctx.scale(scan.canvas.width / pageWidth, scan.canvas.height / pageHeight)
      ctx.fillStyle = 'rgba(30,36,27,.36)'
      ctx.beginPath()
      ctx.rect(0, 0, pageWidth, pageHeight)
      ctx.rect(x, y, width, height)
      ctx.fill('evenodd')
      ctx.strokeStyle = '#d73c19'
      ctx.lineWidth = 4 * pageWidth / (scale * scan.canvas.width)
      ctx.strokeRect(x, y, width, height)
      setShown(true)
    } catch (e) {
      setError(e instanceof Error ? e.message : uiText("无法读取本机原图"))
    } finally { setLoading(false) }
  }
  return <details className="advanced source-location">
    <summary>{uiText("原帖定位")}</summary>
    <p>{typeof page === 'string' || typeof page === 'number' ? page : ''} · xywh ({[x, y, width, height].join(', ')})</p>
    {typeof member === 'string' && <p>{member}</p>}
    {local ? <button disabled={loading} onClick={() => void display()}>{uiText("原图")}</button>
      : <label>{uiText("选择同一坐标系的原图")}<input type="file" accept="image/png,image/jpeg,image/webp"
          disabled={loading} onChange={(event) => {
            const file = event.target.files?.[0]
            event.target.value = ''
            if (file) void display(file)
          }} /></label>}
    {shown && !local && !glyph.metadata?.page_sha256 && <p>{uiText("原图未经校验")}</p>}
    {error && <p role="status">{error}</p>}
    <canvas hidden={!shown} ref={canvas} aria-label={uiText("原帖定位")} />
    {shown && <button onClick={() => {
      const target = dialog.current?.querySelector('canvas')
      if (!target || !canvas.current) return
      target.width = canvas.current.width
      target.height = canvas.current.height
      target.getContext('2d')!.drawImage(canvas.current, 0, 0)
      dialog.current?.showModal()
    }}>{uiText("放大原图")}</button>}
    <dialog ref={dialog} className="page-zoom" aria-label={uiText("原帖定位")}>
      <button onClick={() => dialog.current?.close()}>{uiText("关闭")}</button>
      <canvas />
    </dialog>
  </details>
}

export function SourceStudy({ items, remove }: { items: Glyph[]; remove: (glyph: Glyph) => void }) {
  if (!items.length) return null
  return <section className="source-study">
    <h3>{uiText("跨帖比较")}</h3>
    <div className="glyph-grid">
      {items.map((g) => <article key={g.id}>
        <img src={g.asset.url} alt={g.character} />
        <b>{g.character}</b> · {codepoints(g.character).join(' ')}
        <p>{g.source.work || g.source.dataset}</p>
        <p>{[g.source.calligrapher, g.source.period, g.source.writing_tradition, g.source.license].filter(Boolean).join(' · ')}</p>
        {g.source.source_uri && /^https?:\/\//i.test(g.source.source_uri) &&
          <a href={g.source.source_uri} target="_blank" rel="noopener noreferrer">{uiText("来源")}</a>}
        <SourceLocation glyph={g} />
        <button onClick={() => remove(g)}>{uiText("移出比较")}</button>
      </article>)}
    </div>
  </section>
}
