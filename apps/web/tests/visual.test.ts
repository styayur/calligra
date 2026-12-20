import assert from 'node:assert/strict'
import {
  extractVisualProfile,
  profileCost,
  projectionTransport,
  experimentalDifference,
} from '../src/lib/visual'
import { selectSequence } from '../src/lib/beam'
import { layoutText, placeGlyph } from '../src/lib/composition'
import { balanceRollPage, paginateRoll, rollArtwork, rollGrid, zipFiles } from '../src/lib/longRoll'
import { balanceOriginals, balanceTrack, isFlowCharacter, transitionCost } from '../src/lib/opticalFlow'
import { neighboringCrops, sourceCrop } from '../src/lib/inkGeometry'
import type { Glyph } from '../src/types'
const n = 64
const field = (test: (x: number, y: number) => boolean) =>
  Float32Array.from({ length: n * n }, (_, i) => (test(i % n, Math.floor(i / n)) ? 1 : 0))
const square = extractVisualProfile(field((x, y) => x >= 16 && x < 48 && y >= 16 && y < 48))
assert.deepEqual(square.bbox, [0.25, 0.25, 0.5, 0.5])
assert.equal(square.aspectRatio, 1)
assert.equal(square.inkDensity, 0.25)
assert.deepEqual(square.centroid, [0.5, 0.5])
assert.equal(square.topology.components, 1)
assert.equal(square.topology.holes, 0)
assert.equal(square.distance[2], 0.25)
assert.equal(profileCost(square, [square]), 0)
const empty = extractVisualProfile(new Float32Array(n * n))
assert.equal(empty.empty, true)
assert.ok(JSON.stringify(empty).includes('null') === false, 'all empty descriptors finite')
const ring = extractVisualProfile(
  field(
    (x, y) =>
      x >= 12 && x < 52 && y >= 12 && y < 52 && !(x >= 20 && x < 44 && y >= 20 && y < 44),
  ),
)
assert.equal(ring.topology.holes, 1)
assert.equal(ring.topology.euler, 0)
const line = extractVisualProfile(field((x, y) => y === 32 && x >= 16 && x <= 48))
assert.equal(line.skeleton.endpoints, 2)
assert.equal(line.skeleton.branches, 0)
assert.equal(line.skeleton.length, 0.5)
const pair = extractVisualProfile(
  field((x, y) => y >= 20 && y < 40 && ((x >= 8 && x < 20) || (x >= 40 && x < 52))),
)
assert.equal(pair.topology.components, 2)
assert.equal(pair.persistence.filter((b) => b[1] - b[0] > 0.9).length, 2)
assert.equal(projectionTransport([1, 0], [0, 1]), 0.5)
assert.deepEqual(experimentalDifference(ring, ring), {
  transport: 0,
  topology: 0,
  persistence: 0,
})
const opts = {
  layout: 'vertical-rtl' as const,
  columns: 5,
  size: 160,
  gap: 12,
  margin: 64,
  punctuation: false,
}
const layout = layoutText('山'.repeat(1000), opts)
assert.equal(layout.positions.length, 1000)
assert.ok(layout.width <= 8000 && layout.width * layout.height <= 20_000_000)
assert.ok(
  layout.positions.every(
    (p) => p.x > 0 && p.x < layout.width && p.y > 0 && p.y < layout.height,
  ),
)
assert.throws(() => layoutText('山'.repeat(1001), opts))
const pages = paginateRoll('山'.repeat(1001), {
  rows: 12,
  columns: 8,
  vertical: true,
  punctuation: false,
})
assert.equal(pages.length, 11)
assert.equal(pages.flatMap((p) => p.slots).length, 1001)
assert.equal(pages[0].slots[0].column, 7)
const multiline = paginateRoll('山水\n明月', {
  rows: 12,
  columns: 8,
  vertical: true,
  punctuation: false,
})
assert.equal(multiline[0].slots[2].column, 6)
const candidates = new Map([
  [
    '山',
    [
      { id: 'a', character: '山', profile: square },
      { id: 'b', character: '山', profile: square },
    ],
  ],
])
const chosen = await selectSequence([...('山'.repeat(1001) + '缺')], candidates, [square], {
  width: 8,
  variation: 0.2,
})
assert.equal(chosen.length, 1002)
assert.equal(chosen.at(-1), null)
assert.ok(chosen.includes('a') && chosen.includes('b'))

const regular = { dataset: 'test', work: 'A', style: '楷书' }
const running = { dataset: 'test', work: 'B', style: '行书' }
const flow = { vertical: true, intensity: 1 }
const choicesAt = [
  [{ character: '上', id: 'anchor', profile: square, source: regular }],
  [{ character: '下', id: 'a', profile: square, source: running },
    { character: '下', id: 'b', profile: square, source: regular }],
]
const pickPair = (lineStarts: Set<number>) => selectSequence(['上', '下'], new Map(), [square], {
  choicesAt, lineStarts, flow, width: 4, variation: 0,
})
assert.deepEqual(await pickPair(new Set()), ['anchor', 'b'])
assert.deepEqual(await pickPair(new Set([1])), ['anchor', 'a'], 'no transition cost across lines')
assert.equal(transitionCost(square, square, true, regular, undefined), 0)
const historical = { ...regular, source_role: 'historical-original' as const }
const pale = extractVisualProfile(Float32Array.from(field((x, y) => x >= 16 && x < 48 && y >= 16 && y < 48), v => v * .5))
assert.ok(transitionCost(square, pale, true, historical, historical) > 0)
assert.equal(transitionCost(square, pale, true, historical, undefined), 0)
assert.ok(isFlowCharacter('〲', true))
assert.ok(!isFlowCharacter('〲', false) && !isFlowCharacter('、', true))
const left = extractVisualProfile(field((x, y) => x >= 6 && x < 38 && y >= 16 && y < 48))
const short = extractVisualProfile(field((x, y) => x >= 16 && x < 48 && y >= 26 && y < 38))
const cells = [left, square, short, square].map((profile, i) => ({
  width: .86, height: .86, cellWidth: 1, cellHeight: 1, x: .5, cellX: .5, y: i + .5, cellY: i + .5, profile,
}))
const moved = balanceTrack(cells, true, 1)
assert.ok(moved[0].x > .5, 'bring left-heavy glyphs back towards the line axis')
assert.ok(moved[1].y > cells[1].y, 'share the space before a short character')
assert.ok(moved[2].scale > 1 && moved[2].scale <= 1.06)
assert.deepEqual(balanceTrack(cells, true, 0), cells.map(({ x, y }) => ({ x, y, scale: 1 })))
assert.deepEqual(balanceTrack(cells, true, 1), moved, 'deterministic and non-mutating')
for (const [i, { x, y, scale }] of moved.entries()) {
  assert.ok(Math.abs(x - .5) + .43 * scale <= .491 && Math.abs(y - i - .5) + .43 * scale <= .491)
}

const glyph: Glyph = { id: 'source', character: '山', source: regular, provenance: { type: 'original' },
  transform: { x: 0, y: 0, scaleX: 1, scaleY: 1, rotation: 0, skewX: 0, skewY: 0 },
  appearance: { opacity: 1, blendMode: 'multiply' },
  asset: { type: 'raster', width: 32, height: 32, bbox: [0, 0, 32, 32], url: '/sample.png' } }
const scan = (id: string, box: number[], digest = 'a'.repeat(64)): Glyph => ({
  ...glyph, id, metadata: { page_sha256: digest, source_bbox: box, page_size: [1024, 2048] },
})
const first = scan('source', [40, 20, 90, 90])
const next = scan('next', [36, 112, 110, 88])
const distant = scan('distant', [390, 880, 110, 88])
const own = sourceCrop(first), near = sourceCrop(next)
assert.ok(neighboringCrops(own, near, true))
assert.ok(!neighboringCrops(near, own, true))
assert.ok(!neighboringCrops(own, near, false))
assert.ok(!neighboringCrops(own, sourceCrop(distant), true))
assert.ok(!neighboringCrops(own, sourceCrop(scan('other', [36, 112, 110, 88], 'b'.repeat(64))), true))
assert.equal(sourceCrop({ ...first, provenance: { type: 'font' } }), undefined)
assert.equal(sourceCrop(scan('forged', [40, 20, 90, 90], 'page-1')), undefined)
for (const box of [[1, 2], [0, 0, 0, 100], [0, 1, 1025, 2], [NaN, 0, 2, 5], [-1, 0, 2, 3]])
  assert.equal(sourceCrop(scan('bad', box)), undefined)
const candidate = (glyph: Glyph) => ({ id: glyph.id, profile: square, character: '山', glyph })
const choose = (reset: boolean) => selectSequence(['山', '山'], new Map(), [left], {
  choicesAt: [[candidate(first)], [candidate(distant), candidate(next)]],
  width: 4, variation: 0, lineStarts: reset ? new Set([1]) : undefined, flow,
})
assert.deepEqual(await choose(false), ['source', 'next'], 'prefer scan neighbors over ID order')
assert.deepEqual(await choose(true), ['source', 'distant'], 'source continuity stops at column breaks')
const forbidden = { ...next, source: { ...next.source, writing_tradition: 'Japanese' } }
const allowed = (g: Glyph) => candidate({ ...g, source: { ...g.source, writing_tradition: 'Chinese' } })
assert.deepEqual(await selectSequence(['山', '山'], new Map(), [left], {
  choicesAt: [[allowed(first)], [allowed(distant), candidate(forbidden)]],
  width: 4, variation: 0, policy: { writing_tradition: 'Chinese' }, flow,
}), ['source', 'distant'], 'a near source cannot override the requested tradition')
assert.deepEqual(await selectSequence(['山', '山'], new Map(), [left], {
  choicesAt: [[candidate(first)], [candidate(distant), candidate(next)]],
  width: 4, variation: 0, flow: { vertical: true, intensity: 0 },
}), ['source', 'distant'], 'zero intensity disables the source preference')

// A real scan may have highly unequal crop sizes. Verify rhythmic spacing
// and the guaranteed minimum raster clearance in both directions.
for (const vertical of [true, false]) {
  const track = Array.from({ length: 24 }, (_, i) => {
    const side = i % 3 ? .86 : .38
    const x = vertical ? .5 : .5 + 1.13 * i
    const y = vertical ? .5 + 1.13 * i : .5
    return { x, y, cellX: x, cellY: y, cellWidth: 1, cellHeight: 1, width: vertical ? .86 : side,
      height: vertical ? side : .86, crop: i % 3 ? own : near, profile: i % 3 ? square : short }
  })
  const result = balanceTrack(track, vertical, 1)
  assert.deepEqual(result, balanceTrack(track, vertical, 1))
  assert.deepEqual(balanceTrack(track, vertical, 0), track.map(({ x, y }) => ({ x, y, scale: 1 })))
  let last = 0
  for (const [i, { x, y, scale }] of result.entries()) {
    const along = vertical ? y : x
    const half = (vertical ? track[i].height : track[i].width) * scale / 2
    assert.ok(along - half >= last + (i ? .15 : .01) - 1e-8, 'respect inter-cell gap and gutter')
    assert.ok(Math.abs((vertical ? x : y) - .5) + .43 * scale <= .491)
    last = along + half
  }
  assert.ok(last <= 23 * 1.13 + .991)
}
const split = [placeGlyph(first, 50, 50, 100), undefined, placeGlyph(next, 50, 250, 100)]
balanceOriginals(split, new Map([['source', left], ['next', short]]), true, 100)
assert.deepEqual(split.map(g => g?.transform.y), [50, undefined, 250], 'keep restoration space clear')
assert.equal(split[0]?.asset.url, first.asset.url)
assert.equal(first.transform.x, 0)
for (const vertical of [false, true]) {
  const options = { rows: 12, columns: 8, vertical, punctuation: false }
  const [page] = paginateRoll('山缺山', options)
  const grid = rollGrid(page, options, true)
  assert.deepEqual(grid.center(page.slots[1]), { x: 400, y: 540 }, 'center a short work, including lacunae')
  page.slots[0].glyph = page.slots[2].glyph = glyph
  balanceRollPage(page, grid, new Map([[glyph.id, left]]), vertical)
  const artwork = rollArtwork(page, options)
  assert.deepEqual(artwork.glyphs.map((g) => g.transform), [page.slots[0].position, page.slots[2].position])
  assert.equal(page.slots[1].position, undefined)
  assert.equal(glyph.transform.x, 0)
  assert.equal(artwork.glyphs[0].appearance.opacity, 1)
}
const cancel = new AbortController()
cancel.abort()
await assert.rejects(() =>
  selectSequence(['山'], candidates, [square], {
    width: 4,
    variation: 0.2,
    signal: cancel.signal,
  }),
)
const zip = zipFiles([{ name: 'test.txt', data: new TextEncoder().encode('hello') }])
assert.equal(new DataView(await zip.arrayBuffer()).getUint32(0, true), 0x04034b50)
const shared = new SharedArrayBuffer(16)
const selected = new Uint8Array(shared, 4, 3)
selected.set([17, 34, 51])
const sharedZip = zipFiles([{ name: 'shared.bin', data: selected }])
selected.fill(99)
const sharedBytes = new Uint8Array(await sharedZip.arrayBuffer())
const sharedHeader = new DataView(sharedBytes.buffer)
assert.equal(sharedHeader.getUint32(18, true), 3)
assert.deepEqual([...sharedBytes.slice(30 + sharedHeader.getUint16(26, true), 43)], [17, 34, 51], 'ZIP must snapshot exactly the selected shared-buffer bytes')
console.log(
  'PASS: geometry, moments, EDT, skeleton, topology, H0, OT, 1000-limit, pagination, 1001-position beam, variation, cancellation, ZIP',
)
