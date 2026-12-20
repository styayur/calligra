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
