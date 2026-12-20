import type { GlyphSource } from '../types/glyph'
import type { VisualProfile } from './visual'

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
}

const clamp = (value: number, limit: number) => Math.max(-limit, Math.min(limit, value))

/** Balance one uninterrupted line without changing advances. The x/y return
 * values are absolute centers, scale is a uniform multiplier of the raster. */
export function balanceTrack(cells: OpticalCell[], vertical: boolean, strength: number) {
  if (!cells.length || !strength) return cells.map(({ x, y }) => ({ x, y, scale: 1 }))
  const axis = vertical ? 1 : 0
  const masses = cells.map(({ profile, width, height }) =>
    profile.inkDensity * Math.max(width, height) ** 2)
  const ordered = [...masses].sort((a, b) => a - b)
  const median = (ordered[Math.floor((ordered.length - 1) / 2)] + ordered[Math.floor(ordered.length / 2)]) / 2
  const measured = cells.map((cell, i) => {
    const { profile, width, height, cellWidth, cellHeight, x, y } = cell
    // Keep the contrast between simple and complex characters. Limit the
    // mass correction to 6% and reserve a 0.01 em gutter inside each edge.
    const delta = .16 * (median - masses[i]) / Math.max(.001, median + masses[i])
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
  return style + work + .16 * weight + .38 * edge
}
