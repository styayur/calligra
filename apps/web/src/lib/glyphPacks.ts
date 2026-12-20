import { uiText } from "../i18n"
import { imageDimensions } from './extraction'
import { sha256 } from './fontShaper'
import { textCharacters } from './identity'
import { validateProject } from './project'
import type { Glyph } from '../types'

export interface GlyphPack {
  id: string
  name: string
  version: string
  enabled: boolean
  count: number
  source: string
}

export interface PackedGlyph extends Glyph {
  packId: string
}

// These collections contain machine suggestions, including their transcription.
export function isReviewPack(id: unknown) {
  return id === 'review-cn-012' || id === 'review-kr-012' || id === 'review-jcg-012'
}

export function pendingReading(glyph: Glyph) {
  return glyph.metadata?.glyph_review === 'pending' || isReviewPack(glyph.metadata?.pack_id)
}

export function readingLabel(glyph: Glyph) {
  if (pendingReading(glyph)) return uiText("待校对")
  if (glyph.metadata?.glyph_review === 'user-confirmed' && !glyph.metadata.pack_id) return uiText("已校对")
  return glyph.metadata?.history_unverified ? uiText("本机导入") : uiText("原帖")
}

/** An index is an integrity receipt. The user still verifies the publisher and rights. */
export async function* readGlyphChunks(files: File[], options: {
  installed?: (pack: GlyphPack, digest: string, count: number) => Promise<number | undefined>
  signal?: AbortSignal
} = {}) {
  const invalid = () => new Error(uiText("字库索引与分包不符"))
  const byName = new Map(files.map((file) => [file.name, file]))
  const index = byName.get('index.json')
  if (!index || files.length === 1) {
    for (const file of files) {
      if (options.signal?.aborted) return
      yield { ...await parseGlyphPack(file), digest: undefined, unchanged: false }
    }
    return
  }
  if (byName.size !== files.length || index.size > 2 * 1024 * 1024) throw invalid()
  const receipt = JSON.parse(await index.text())
  if (receipt?.schema_version !== 1 || !Array.isArray(receipt.chunks) ||
      receipt.chunks.length !== files.length - 1) throw invalid()
  byName.delete(index.name)
  const ordered: File[] = []
  let total = 0
  for (const chunk of receipt.chunks) {
    const file = byName.get(chunk?.file)
    if (!file || file.size !== chunk.bytes || file.size > 32 * 1024 * 1024 ||
        !Number.isInteger(chunk.count) || chunk.count < 1 || chunk.count > 256 ||
        !/^[0-9a-f]{64}$/.test(chunk.sha256)) throw invalid()
    total += chunk.count
    ordered.push(file)
    byName.delete(file.name)
  }
  if (total !== receipt.count) throw invalid()
  for (const [i, file] of ordered.entries()) {
    if (options.signal?.aborted) return
    const chunk = receipt.chunks[i]
    const bytes = await file.arrayBuffer()
    if (await sha256(bytes) !== chunk.sha256) throw invalid()
    // Never trust receipts supplied by the picker. Only skip decoding when the
    // verified bytes were already committed in this local database.
    const count = await options.installed?.(receipt, chunk.sha256, chunk.count)
    if (count !== undefined) {
      yield { pack: { ...receipt, count }, glyphs: [] as PackedGlyph[], unchanged: true, digest: chunk.sha256 as string }
      continue
    }
    const parsed = await parseGlyphPackBytes(bytes)
    const { pack, glyphs } = parsed
    if (pack.id !== receipt.id || pack.version !== receipt.version || pack.name !== receipt.name ||
        pack.source !== receipt.source || glyphs.length !== chunk.count) throw invalid()
    yield { ...parsed, digest: chunk.sha256 as string, unchanged: false }
  }
}

export async function parseGlyphPack(file: File): Promise<{ pack: GlyphPack; glyphs: PackedGlyph[] }> {
  if (!file.size || file.size > 32 * 1024 * 1024) throw new Error(uiText("字库分包上限为 32 MiB"))
  return parseGlyphPackBytes(await file.arrayBuffer())
}

async function parseGlyphPackBytes(bytes: ArrayBuffer) {
  const value = JSON.parse(new TextDecoder().decode(bytes))
  if (!value || value.schema_version !== 1 || typeof value.id !== 'string' ||
      !/^[a-z][a-z0-9-]{1,47}$/.test(value.id) ||
      typeof value.version !== 'string' || !/^[a-zA-Z0-9._-]{1,32}$/.test(value.version) ||
      typeof value.name !== 'string' || !value.name.trim() || value.name.length > 96 ||
      typeof value.source !== 'string' || !value.source.trim() || value.source.length > 256 ||
      !Array.isArray(value.glyphs) || !value.glyphs.length || value.glyphs.length > 256)
    throw new Error(uiText("无效的字库分包清单"))
  const pack = { id: value.id, name: value.name.trim(), version: value.version, source: value.source.trim(),
    enabled: !isReviewPack(value.id), count: 0 }
  const project = validateProject({
    version: 2,
    canvas: { width: 100, height: 100, background: '#ffffff' },
    glyphs: value.glyphs.map((glyph: Glyph, index: number) => ({
      ...glyph, id: String(index), glyph_id: String(index), textRange: undefined,
    })),
  })
  const glyphs = new Map<string, PackedGlyph>()
  const verify = async (glyph: typeof project.glyphs[number]): Promise<PackedGlyph> => {
    const license = glyph.source.license?.trim().toUpperCase().replace(/[\s_-]+/g, '-') || ''
    const cc = glyph.source.license_url?.toLowerCase().match(/creativecommons\.org\/licenses\/([a-z-]+)\/([0-9.]+)/)
    if (license.startsWith('CC-BY')) glyph.source.license = license
    if (glyph.provenance.type !== 'original' || glyph.variant?.type === 'font-alternate' ||
        glyph.variant?.font_glyph_id != null || glyph.source.source_role === 'coverage-fallback' ||
        glyph.source.rights?.font_license === true || glyph.metadata?.font_id != null ||
        (cc && license !== 'CC-' + cc[1].toUpperCase() + '-' + cc[2]) ||
        (license.startsWith('CC-BY') && (glyph.source.rights?.attribution_required !== true ||
          (license.includes('-SA') && glyph.source.rights?.share_alike_required !== true) ||
          (license.includes('-NC') && glyph.source.rights?.commercial_use !== false) ||
          license.includes('-ND'))) ||
        textCharacters(glyph.character).length !== 1 ||
        !glyph.character.trim() || glyph.asset.type !== 'raster' ||
        !/^data:image\/png;base64,[A-Za-z0-9+/]+={0,2}$/.test(glyph.asset.url) ||
        !/^[0-9a-f]{64}$/.test(glyph.asset.checksum ?? '') ||
        !/^[0-9a-f]{64}$/.test(glyph.source.source_checksum ?? '') ||
        !glyph.source.license?.trim() ||
        (glyph.source.source_uri && !/^https?:\/\//i.test(glyph.source.source_uri)))
      throw new Error(uiText("每个字形需要单字、PNG、来源、授权和校验值"))
    const decoded = atob(glyph.asset.url.split(',')[1])
    const bytes = new Uint8Array(decoded.length)
    for (let i = 0; i < decoded.length; i++) bytes[i] = decoded.charCodeAt(i)
    const size = imageDimensions(bytes)
    if (!size || bytes[0] !== 137 || decoded.length > 16 * 1024 * 1024 ||
        !size[0] || !size[1] || Math.max(...size) > 8192 || size[0] * size[1] > 16_000_000 ||
        size[0] !== glyph.asset.width || size[1] !== glyph.asset.height)
      throw new Error(uiText("字形尺寸与清单不一致"))
    const hash = await sha256(bytes.buffer)
    if (hash !== glyph.asset.checksum) throw new Error(uiText("字形校验值不一致"))
    const bitmap = await createImageBitmap(new Blob([bytes], { type: 'image/png' }))
    try {
      if (bitmap.width !== size[0] || bitmap.height !== size[1])
        throw new Error(uiText("字形尺寸与清单不一致"))
    } finally { bitmap.close() }
    const key = JSON.stringify([pack.id, glyph.character, glyph.source.source_checksum, glyph.variant?.id, hash])
    const id = 'pack-' + await sha256(new TextEncoder().encode(key).buffer)
    const { glyph_id: _instance, ...record } = glyph
    return {
      ...record, id, packId: pack.id,
      source: { ...record.source, dataset: pack.name, source_collection: pack.source, dataset_version: pack.version },
      metadata: { ...record.metadata, pack_id: pack.id, history_unverified: true },
    }
  }
  // Preserve input order. A large scan is decoded on its own on small devices.
  for (let start = 0; start < project.glyphs.length;) {
    const batch = project.glyphs.slice(start, start + 4)
    if (batch.some(g => g.asset.width * g.asset.height > 1_000_000)) batch.length = 1
    for (const record of await Promise.all(batch.map(verify))) glyphs.set(record.id, record)
    start += batch.length
  }
  return { pack, glyphs: [...glyphs.values()] }
}
