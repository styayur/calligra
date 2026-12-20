import type { GlyphInstance, GlyphSource } from '../types/glyph'
import type { VisualProfile } from './visual'
import { neighboringCrops, sourceCrop, type SourceCrop } from './inkGeometry'

/** A raster and its reserved cell in em. The measured profile includes the
 * letterbox added by featureCache, so its coordinates use the longer side. */
export interface OpticalCell {
  profile: VisualProfile
  width: number
  height: number
  x: number
  y: number
  cellX: number
  cellY: number
  cellWidth: number
  cellHeight: number
  crop?: SourceCrop
}

const clamp = (value: number, limit: number) => Math.max(-limit, Math.min(limit, value))
export function isFlowCharacter(text: string, vertical: boolean) {
  // Vertical kana repeat marks often sit inside continuous manuscript
  // columns. Their Unicode Script is Common, unlike the surrounding kana.
  return /^[\p{Script=Han}\p{Script=Hangul}\p{Script=Hiragana}\p{Script=Katakana}]/u.test(text) ||
    (vertical && /^[\u3031-\u3035]$/u.test(text))
}

function median(values: number[]) {
  const sorted = [...values].sort((a, b) => a - b)
  return (sorted[Math.floor((sorted.length - 1) / 2)] + sorted[Math.floor(sorted.length / 2)]) / 2
}

/** Compare widths in page pixels only within one scan. Native size and
 * stroke thickness temper the tendency to enlarge a small kana like a full
 * ideograph. Never stretch one axis, redraw a stroke or modify the alpha. */
function historicalScales(cells: OpticalCell[], masses: number[], strength: number) {
  const sizes = new Map<string, number[]>()
  const widths = cells.map(({ profile, width, height, crop }) => {
    if (crop) {
      const group = sizes.get(crop.page) || []
      group.push(Math.max(crop.width, crop.height))
      sizes.set(crop.page, group)
    }
    return profile.distance[0] * Math.max(width, height)
  })
  const typical = new Map([...sizes].filter(([, sizes]) => sizes.length >= 3)
    .map(([key, sizes]) => [key, median(sizes)]))
  const weight = median(widths), mass = median(masses)
  return cells.map(({ width, height, crop, cellWidth, cellHeight }, i) => {
    const reference = crop && typical.get(crop.page)
    const native = crop && reference ? Math.log(Math.max(crop.width, crop.height) / reference) : 0
    const thickness = widths[i] && weight ? Math.log(weight / widths[i]) : 0
    const density = (mass - masses[i]) / Math.max(.001, mass + masses[i])
    const delta = .25 * clamp(native, .6) + .38 * clamp(thickness, .5) + .4 * clamp(density, .25)
    return Math.min(1 + strength * Math.max(-.2, Math.min(.11, delta)),
      (cellWidth - .02) / width, (cellHeight - .02) / height)
  })
}

/** Bounded least squares on the visible gaps, with a weak spring to each
 * requested center. Neighboring rasters (including transparent margins)
 * retain the user's minimum gap. Only uninterrupted historical tracks may
 * share unused space. Missing glyphs and non-CJK clusters are barriers. */
function balanceHistorical(cells: OpticalCell[], masses: number[], vertical: boolean, strength: number) {
  const scales = historicalScales(cells, masses, strength)
  const axis = vertical ? 1 : 0
  const rows = cells.map((c, i) => {
    const { profile, width, height, cellWidth, cellHeight, cellX, cellY } = c
    const along = vertical ? cellY : cellX, across = vertical ? cellX : cellY
    const span = vertical ? cellHeight : cellWidth
    const half = scales[i] * (vertical ? height : width) / 2
    const room = ((vertical ? cellWidth : cellHeight) - scales[i] * (vertical ? width : height) - .02) / 2
    const side = Math.max(width, height) * scales[i]
    const start = along + (profile.bbox[axis] - .5) * side
    const end = start + profile.bbox[axis + 2] * side
    const drift = (profile.centroid[1 - axis] - .5) * side
    return { along, across, span, half, start, end, side, room: Math.max(0, room), drift, lead: 0, shift: 0 }
  })
  const gaps = rows.slice(1).map((r, i) => r.start - rows[i].end)
  const average = gaps.reduce((a, b) => a + b, 0) / gaps.length
  // Short inscriptions retain their own cadence. Bring long columns
  // towards the same reference gap, preserving the configured pitch.
  const blend = Math.min(.7, Math.max(0, (cells.length - 4) / 7))
  const typical = median(masses)
  const spacing = gaps.map((gap, i) => {
    const a = rows[i], b = rows[i + 1]
    const reserved = Math.max(0, b.along - a.along - (a.span + b.span) / 2)
    const clearance = b.along - a.along - a.half - b.half - reserved - .02
    // Two facing skeleton ends can suggest a join, but are not proof of
    // ductus. Require corroborating placement on the original sheet.
    const exit = cells[i].profile.flowEdges[vertical ? 3 : 1]
    const entry = cells[i + 1].profile.flowEdges[vertical ? 2 : 0]
    const joint = neighboringCrops(cells[i].crop, cells[i + 1].crop, vertical) &&
      exit.length && entry.length && exit[1] < -.4 && entry[1] < -.4
    if (joint) {
      const correction = clamp(.16 * ((exit[0] - .5) * a.side - (entry[0] - .5) * b.side), .018)
      a.lead -= correction
      b.lead += correction
    }
    const pressure = (masses[i] + masses[i + 1]) / Math.max(.001, 2 * typical)
    const pitch = b.along - a.along
    const local = Math.min(average - Math.min(.045, .18 / gaps.length), pitch - .78)
    const target = local + blend * (pitch - .84 - local) + .018 * clamp(pressure - 1, 1) - (joint ? .024 : 0)
    return { error: (gap - target) * strength, clearance: Math.max(0, clearance) }
  })
  // Fixed forward/backward passes bound the cost and avoid a directional
  // bias. All iterates are feasible, even when there is no spare space.
  for (let pass = 0; pass < 12; pass++) {
    for (let j = 0; j < rows.length; j++) {
      const i = pass % 2 ? rows.length - 1 - j : j
      const row = rows[i], before = spacing[i - 1], after = spacing[i]
      const front = before ? rows[i - 1].shift : 0
      const back = after ? rows[i + 1].shift : 0
      const edge = Math.max(0, row.span / 2 - row.half - .01)
      const min = before ? front - before.clearance : -edge
      const max = after ? back + after.clearance : edge
      const shift = ((before ? front - before.error : 0) + (after ? back + after.error : 0))
        / (before && after ? 2.065 : 1.24)
      row.shift = Math.max(min, Math.min(max, clamp(shift, .26 * strength)))
    }
  }
  return rows.map(({ along, across, drift, room, shift, lead }, i) => {
    const axisCenter = across + clamp(strength * (-.9 * drift + lead), Math.min(room, .105))
    return { x: vertical ? axisCenter : along + shift, y: vertical ? along + shift : axisCenter, scale: scales[i] }
  })
}

/** Balance one uninterrupted line without changing advances. The x/y return
 * values are absolute centers, scale is a uniform multiplier of the raster. */
export function balanceTrack(cells: OpticalCell[], vertical: boolean, strength: number) {
  if (!cells.length || !strength) return cells.map(({ x, y }) => ({ x, y, scale: 1 }))
  const axis = vertical ? 1 : 0
  const masses = cells.map(({ profile, width, height }) =>
    profile.inkDensity * Math.max(width, height) ** 2)
  if (cells.length > 1 && cells.every((cell) => cell.crop)) return balanceHistorical(cells, masses, vertical, strength)
  const typical = median(masses)
  const measured = cells.map((cell, i) => {
    const { profile, width, height, cellWidth, cellHeight, x, y } = cell
    // Keep the contrast between simple and complex characters. Limit the
    // mass correction to 6% and reserve a 0.01 em gutter inside each edge.
    const delta = .16 * (typical - masses[i]) / Math.max(.001, typical + masses[i])
    const scale = Math.min(1 + strength * clamp(delta, .06),
      (cellWidth - .02) / width, (cellHeight - .02) / height)
    const side = Math.max(width, height) * scale
    const start = (vertical ? y : x) + (profile.bbox[axis] - .5) * side
    const end = start + profile.bbox[axis + 2] * side
    const drift = (vertical ? x - cell.cellX : y - cell.cellY) + (profile.centroid[1 - axis] - .5) * side
    return { scale, start, end, drift }
  })
  return cells.map(({ x, y, width, height, cellWidth, cellHeight, cellX, cellY }, i) => {
    const { start, end, scale, drift } = measured[i]
    const before = measured[i - 1], after = measured[i + 1]
    // One simultaneous diffusion step on the measured ink gaps. Anchor
    // both ends so short lines, deliberate spaces and lacunae stay intact.
    const shift = before && after
      ? strength * clamp(.32 * ((after.start - end) - (start - before.end)), .085) : 0
    const align = -strength * clamp(.65 * drift, .08)
    const roomX = Math.max(0, (cellWidth - width * scale - .02) / 2)
    const roomY = Math.max(0, (cellHeight - height * scale - .02) / 2)
    return {
      x: cellX + clamp(x - cellX + (vertical ? align : shift), roomX),
      y: cellY + clamp(y - cellY + (vertical ? shift : align), roomY),
      scale,
    }
  })
}

/** Apply to newly generated original instances only. Missing positions
 * stay in the array until here to prevent reflow across a restoration. */
export function balanceOriginals(positions: (GlyphInstance | undefined)[], profiles: ReadonlyMap<string, VisualProfile>,
  vertical: boolean, size: number) {
  const track: { glyph: GlyphInstance; cell: OpticalCell }[] = []
  const flush = () => {
    balanceTrack(track.map(({ cell }) => cell), vertical, 1).forEach(({ x, y, scale }, i) => {
      const { transform } = track[i].glyph
      transform.x = x * size
      transform.y = y * size
      transform.scaleX *= scale
      transform.scaleY *= scale
    })
    track.length = 0
  }
  for (const glyph of positions) {
    const profile = glyph && profiles.get(glyph.glyph_id)
    if (!glyph || glyph.provenance.type !== 'original' || !profile || profile.empty ||
        !isFlowCharacter(glyph.character, vertical)) {
      flush()
      continue
    }
    const { transform, asset } = glyph
    const x = transform.x / size, y = transform.y / size
    const last = track.at(-1)?.cell
    if (last && (vertical ? last.x !== x : last.y !== y)) flush()
    track.push({ glyph, cell: { profile, crop: sourceCrop(glyph), x, y, cellX: x, cellY: y, cellWidth: 1, cellHeight: 1,
      width: asset.width * transform.scaleX / size, height: asset.height * transform.scaleY / size } })
  }
  flush()
}

/** Local transitions for adjacent candidates only. Unknown authorship or a
 * missing edge supplies no evidence of a mismatch. */
export function transitionCost(previous: VisualProfile, next: VisualProfile, vertical: boolean,
  from?: GlyphSource, to?: GlyphSource) {
  const exit = previous.flowEdges[vertical ? 3 : 1]
  const entry = next.flowEdges[vertical ? 2 : 0]
  const edge = exit.length && entry.length
    ? .5 * Math.abs(exit[0] - entry[0]) + .18 * Math.abs(exit[1] - entry[1]) +
      .18 * Math.abs(exit[2] + entry[2]) + .14 * Math.abs(exit[3] + entry[3])
    : 0
  const style = from?.style && to?.style && from.style !== to.style ? .26 : 0
  const work = from?.work && to?.work && from.work !== to.work ? .12 : 0
  const weight = Math.min(1, Math.abs(previous.distance[0] - next.distance[0]) / .035)
  // Density per unit of occupied ink distinguishes a faint crop from a
  // sparse character. Use observed tone only when both are originals.
  const tone = (p: VisualProfile) => Math.min(1, p.inkDensity /
    Math.max(.001, p.bbox[2] * p.bbox[3] * (1 - p.whitespace[4])))
  const contrast = from?.source_role === 'historical-original' && to?.source_role === 'historical-original'
    ? Math.abs(tone(previous) - tone(next)) : 0
  return style + work + .16 * weight + .38 * edge + .22 * contrast
}
