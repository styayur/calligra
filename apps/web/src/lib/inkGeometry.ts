import type { Glyph } from '../types'

/** Geometry in the original scan, independent of the exported mask size.
 * A crop without a page digest cannot establish physical adjacency. */
export interface SourceCrop {
  page: string
  x: number
  y: number
  width: number
  height: number
}

export function sourceCrop(glyph?: Glyph): SourceCrop | undefined {
  if (glyph?.provenance.type !== 'original') return
  const box = glyph.metadata?.source_bbox
  const digest = glyph.metadata?.page_sha256
  if (typeof digest !== 'string' || !/^[0-9a-f]{64}$/i.test(digest) ||
      !Array.isArray(box) || box.length !== 4 || !box.every(Number.isSafeInteger)) return
  const [x, y, width, height] = box
  if (x < 0 || y < 0 || width <= 0 || height <= 0) return
  const dimensions = glyph.metadata?.page_size ?? glyph.metadata?.source_dimensions
  if (Array.isArray(dimensions) && (dimensions.length !== 2 || !dimensions.every(Number.isSafeInteger) ||
      x + width > dimensions[0] || y + height > dimensions[1])) return
  const { work, writing_tradition, style } = glyph.source
  return { page: JSON.stringify([digest.toLowerCase(), work, writing_tradition, style]), x, y, width, height }
}

/** Evidence for consecutive impressions, not a transcription. Allow a small
 * overlap of source boxes at joins. Reject other columns and reversed pairs. */
export function neighboringCrops(a: SourceCrop | undefined, b: SourceCrop | undefined, vertical: boolean) {
  if (!a || !b || a.page !== b.page) return false
  const along = vertical ? b.y - a.y - a.height : b.x - a.x - a.width
  const cross = vertical ? b.x - a.x + (b.width - a.width) / 2 : b.y - a.y + (b.height - a.height) / 2
  const length = vertical ? Math.min(a.height, b.height) : Math.min(a.width, b.width)
  const pitch = (Math.max(a.width, a.height) + Math.max(b.width, b.height)) / 2
  return along >= -.22 * length && along <= .38 * pitch && Math.abs(cross) <= .45 * pitch
}
