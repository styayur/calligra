import type { Crop, InkOptions } from './extraction'
import { uiText } from '../i18n'

// Separable box mean. Replicate edge pixels and round each pass to 8 bits.
function mean(input: Uint8Array, output: Uint8Array, scratch: Uint8Array, width: number, height: number, radius: number) {
  const span = 2 * radius + 1
  function pass(src: Uint8Array, dst: Uint8Array, rows: number, length: number, step: number, stride: number) {
    for (let row = 0; row < rows; row++) {
      const start = row * stride
      let sum = 0
      for (let i = -radius; i <= radius; i++)
        sum += src[start + Math.max(0, Math.min(length - 1, i)) * step]
      for (let i = 0; i < length; i++) {
        dst[start + i * step] = Math.round(sum / span)
        sum += src[start + Math.min(length - 1, i + radius + 1) * step]
             - src[start + Math.max(0, i - radius) * step]
      }
    }
  }
  pass(input, scratch, height, width, 1, width)
  pass(scratch, output, width, height, width, 1)
}

function overlap(a: Crop, b: Crop) {
  const w = Math.max(0, Math.min(a.x + a.width, b.x + b.width) - Math.max(a.x, b.x))
  const h = Math.max(0, Math.min(a.y + a.height, b.y + b.height) - Math.max(a.y, b.y))
  return w * h / (a.width * a.height + b.width * b.height - w * h)
}

// A broad projection peak represents a column. Its repeated spacing is a
// better estimate of character size than the aspect ratio of a long scroll.
function columnPitch(counts: Uint32Array, height: number) {
  const average = counts.reduce((sum, n) => sum + n, 0) / counts.length
  const centered = Float64Array.from(counts, n => n - average)
  const limit = Math.min(Math.floor(counts.length / 2), Math.round(height / 3))
  const correlation = new Float64Array(limit + 1)
  for (let gap = 0; gap <= limit; gap++)
    for (let i = gap; i < counts.length; i++) correlation[gap] += centered[i] * centered[i - gap]
  let pitch = 0
  for (let i = Math.max(8, Math.round(height / 30)); i < limit; i++) {
    if (correlation[i] > correlation[i - 1] && correlation[i] >= correlation[i + 1] &&
        correlation[i] > (pitch ? correlation[pitch] : .15 * correlation[0])) pitch = i
  }
  return pitch
}

function columns(counts: Uint32Array, height: number, pitch: number) {
  const projection = new Float64Array(counts.length)
  const radius = Math.max(1, Math.round(pitch / 12))
  for (let x = 0; x < counts.length; x++) {
    for (let i = Math.max(0, x - radius); i <= Math.min(counts.length - 1, x + radius); i++)
      projection[x] += counts[i]
  }
  const peaks: number[] = []
  for (let x = 1; x < projection.length - 1; x++) {
    if (projection[x] > height * .045 * (2 * radius + 1) &&
        projection[x] > projection[x - 1] && projection[x] >= projection[x + 1]) peaks.push(x)
  }
  const centers: number[] = []
  for (const x of peaks.sort((a, b) => projection[b] - projection[a])) {
    if (centers.every(other => Math.abs(x - other) >= .65 * pitch)) centers.push(x)
  }
  centers.sort((a, b) => a - b)
  function valley(left: number, right: number) {
    let best = left
    for (let i = left + 1; i < right; i++) if (projection[i] < projection[best]) best = i
    return best
  }
  const edges = centers.map((x, i) => valley(Math.max(0, Math.round(x - .65 * pitch),
    i ? Math.round(centers[i - 1] + .2 * pitch) : 0), Math.round(x - .2 * pitch)))
  return centers.map((x, i) => {
    const limit = Math.min(counts.length, Math.round(x + .65 * pitch))
    const right = edges[i + 1] <= limit ? edges[i + 1] :
      valley(Math.min(limit, Math.round(x + .2 * pitch)), limit)
    return { left: edges[i], right }
  }).reverse()
}

// Dynamic programming permits short characters and long descenders. The
// soft height penalty competes with the cost of cutting through a stroke.
function rowBreaks(rows: Uint32Array, pitch: number) {
  const expected = .8 * pitch
  const cost = new Float64Array(rows.length + 1)
  const previous = new Uint32Array(rows.length + 1)
  for (let end = 1; end <= rows.length; end++) {
    const first = Math.max(0, Math.round(end - 1.8 * expected))
    const last = Math.max(1, Math.round(end - .35 * expected))
    let best = Infinity
    for (let start = first; start < last; start++) {
      const candidate = cost[start] + ((end - start) / expected - 1) ** 2
      if (candidate < best) {
        previous[end] = start
        best = candidate
      }
    }
    cost[end] = best + (end === rows.length ? 0 : 7 * Math.min(rows[end - 1], rows[end]) / pitch)
  }
  const breaks = [rows.length]
  for (let y = rows.length; y; y = previous[y]) breaks.push(previous[y])
  return breaks.reverse()
}

/** Vertical scrolls, right to left. Red-channel contrast suppresses many vermilion seals. */
export function locateScroll(image: ImageData, options: Pick<InkOptions, 'threshold' | 'polarity'>): Crop[] {
  if (!Number.isFinite(options.threshold) || options.threshold < 0 || options.threshold > 100)
    throw new Error(uiText("阈值必须在 0 至 100 之间"))
  const step = Math.ceil(Math.max(image.width, image.height) / 2000)
  const width = Math.ceil(image.width / step), height = Math.ceil(image.height / step)
  if (height < 64 || width < height) return []
  const red = new Uint8Array(width * height)
  const mask = new Uint8Array(red.length), scratch = new Uint8Array(red.length)
  for (let y = 0; y < height; y++) {
    for (let x = 0; x < width; x++) {
      const i = 4 * (y * image.width + x) * step
      const value = 255 - Math.round((255 - image.data[i]) * image.data[i + 3] / 255)
      red[y * width + x] = options.polarity === 'light' ? 255 - value : value
    }
  }
  mean(red, mask, scratch, width, height, Math.round(height / 20))
  for (let i = 0; i < red.length; i++) {
    const threshold = (40 + options.threshold) * Math.min(1, mask[i] / 160)
    mask[i] = mask[i] - red[i] > threshold ? 255 : 0
  }
  mean(mask, red, scratch, width, height, 1)
  const counts = new Uint32Array(width)
  for (let i = 0; i < mask.length; i++) {
    mask[i] = red[i] >= 128 ? 1 : 0
    counts[i % width] += mask[i]
  }
  const pitch = columnPitch(counts, height)
  if (!pitch) return []
  const result: Crop[] = []
  for (const { left, right } of columns(counts, height, pitch)) {
    const rows = new Uint32Array(height)
    for (let y = 0; y < height; y++)
      for (let x = left; x < right; x++) rows[y] += mask[y * width + x]
    const breaks = rowBreaks(rows, pitch)
    for (let i = 1; i < breaks.length; i++) {
      let l = right, r = left, t = height, b = 0, ink = 0
      for (let y = breaks[i - 1]; y < breaks[i]; y++) {
        for (let x = left; x < right; x++) {
          if (!mask[y * width + x]) continue
          l = Math.min(l, x)
          r = Math.max(r, x + 1)
          t = Math.min(t, y)
          b = Math.max(b, y + 1)
          ink++
        }
      }
      if (ink < pitch * pitch * .016 || Math.min(r - l, b - t) < .1 * pitch) continue
      const pad = Math.max(1, Math.round(.04 * pitch))
      const x = Math.max(0, l - pad) * step, y = Math.max(0, t - pad) * step
      result.push({ x, y, width: Math.min(image.width, (r + pad) * step) - x,
        height: Math.min(image.height, (b + pad) * step) - y })
    }
  }
  return result
}

/** Irregular scan proposals. Photos, illustrations and registration marks also produce boxes. */
export function locateHistorical(image: ImageData, options: Pick<InkOptions, 'threshold' | 'polarity'>, vertical: boolean): Crop[] {
  if (!Number.isFinite(options.threshold) || options.threshold < 0 || options.threshold > 100)
    throw new Error(uiText("阈值必须在 0 至 100 之间"))
  const step = Math.ceil(Math.max(image.width, image.height) / 1600)
  const width = Math.ceil(image.width / step)
  const height = Math.ceil(image.height / step)
  const side = Math.min(width, height)
  if (side < 64) return []
  const size = width * height
  const gray = new Uint8Array(size)
  const paper = new Uint8Array(size)
  const scratch = new Uint8Array(size)
  const ink = new Uint8Array(size)
  const mask = new Uint8Array(size)
  const queue = new Uint32Array(size)
  const pixels = image.data
  for (let y = 0; y < height; y++) {
    for (let x = 0; x < width; x++) {
      const i = 4 * (y * image.width + x) * step
      const value = (pixels[i] * 19595 + pixels[i + 1] * 38470 + pixels[i + 2] * 7471 + 32768) >> 16
      gray[y * width + x] = 255 - Math.round((255 - value) * pixels[i + 3] / 255)
    }
  }
  mean(gray, paper, scratch, width, height, Math.max(4, Math.round(side / 50)))
  const radius = Math.max(1, Math.floor(side / 400))
  const threshold = 40 + options.threshold
  const proposals: { box: Crop; score: number }[] = []
  const signs = options.polarity === 'auto' ? [1, -1] : [options.polarity === 'dark' ? 1 : -1]
  // The faint pass recovers strokes on darkened paper. Both passes share one
  // proposal budget, with stronger contrast preferred for comparable shapes.
  for (const level of [threshold, Math.round(threshold / 4)]) for (const sign of signs) {
    for (let i = 0; i < size; i++) ink[i] = (paper[i] - gray[i]) * sign >= level ? 255 : 0
    // Suppress isolated flecks. A nonzero box mean dilates surviving strokes.
    mean(ink, mask, scratch, width, height, 1)
    for (let i = 0; i < size; i++) if (mask[i] < 84) ink[i] = 0
    mean(ink, mask, scratch, width, height, radius)
    for (let start = 0; start < size; start++) {
      if (!mask[start]) continue
      let left = width, right = 0, top = height, bottom = 0
      let count = 1
      queue[0] = start
      mask[start] = 0
      for (let current = 0; current < count; current++) {
        const p = queue[current]
        const x = p % width, y = Math.floor(p / width)
        left = Math.min(left, x)
        right = Math.max(right, x)
        top = Math.min(top, y)
        bottom = Math.max(bottom, y)
        for (let ny = Math.max(0, y - 1); ny <= Math.min(height - 1, y + 1); ny++) {
          for (let nx = Math.max(0, x - 1); nx <= Math.min(width - 1, x + 1); nx++) {
            const n = ny * width + nx
            if (!mask[n]) continue
            mask[n] = 0
            queue[count++] = n
          }
        }
      }
      left += radius
      top += radius
      const w = right - radius - left + 1, h = bottom - radius - top + 1
      const small = Math.min(w, h), large = Math.max(w, h)
      if (small < Math.max(4, side / 40) || large > side / 5 || large > 3 * small) continue
      let dark = 0
      for (let y = top; y < top + h; y++) {
        for (let x = left; x < left + w; x++) if (ink[y * width + x]) dark++
      }
      const density = dark / (w * h)
      if (density < .05 || density > .65) continue
      const x = left * step, y = top * step
      const box = { x, y, width: Math.min(image.width - x, w * step), height: Math.min(image.height - y, h * step) }
      proposals.push({ box, score: Math.min(.25, density) * small * (level === threshold ? 1 : .75) })
    }
  }
  const selected: Crop[] = []
  for (const { box } of proposals.sort((a, b) => b.score - a.score)) {
    if (selected.every((other) => overlap(other, box) <= .4)) selected.push(box)
    if (selected.length === 50) break
  }
  return selected.sort((a, b) => vertical ? b.x - a.x || a.y - b.y : a.y - b.y || a.x - b.x)
}
