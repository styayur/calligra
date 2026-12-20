import { uiText } from "../i18n"
import { searchGlyphs } from './client'
import { fontGlyphs } from './fonts'
import type { Glyph } from '../types'
import { candidateCompatible, type CandidatePolicy } from '../lib/candidatePolicy'
import { historicalGlyphs } from './historical'
import { isReviewPack } from '../lib/glyphPacks'
import { installedPacks, packedGlyphs, privateGlyphs } from '../lib/privateLibrary'
export type CandidateSource = 'fonts' | 'original' | 'all' | 'fallback' | 'private'
export interface CandidatePage {
  items: Glyph[]
  hasMore: boolean
  warning: string
}
const pages = new Map<string, { time: number; value: Promise<CandidatePage> }>()
/** Short TTL lets newly imported originals become discoverable. */
export async function candidatePage(
  character: string,
  source: CandidateSource = 'all',
  style = '',
  offset = 0,
  limit = 12,
  policy: CandidatePolicy = {},
): Promise<CandidatePage> {
  if (policy.font_id) return catalogPage(character, 'fonts', '', offset, limit, policy)
  if (source === 'private') {
    const items = await privateGlyphs(character, policy)
    return { items: items.slice(offset, offset + limit), hasMore: offset + limit < items.length, warning: '' }
  }
  const packedPage = () => packedGlyphs(character, policy, {
    offset, limit: limit + 1, matches: (g) =>
      (!isReviewPack(g.metadata?.pack_id) || policy.dataset === g.source.dataset) && (!style || g.source.style === style),
  })
  if ((source === 'all' || source === 'original') && policy.dataset) {
    const pack = (await installedPacks().catch(() => [])).find((pack) => pack.name === policy.dataset)
    if (pack) {
      const items = await packedPage()
      return { items: items.slice(0, limit), hasMore: items.length > limit, warning: pack.enabled ? '' : uiText("可选字库已禁用") }
    }
  }
  const page = await catalogPage(character, source, style, offset, limit, policy)
  if (source !== 'all' && source !== 'original') return page
  const [privateItems, packedItems] = await Promise.all([
    source === 'all' ? privateGlyphs(character, policy).catch(() => []) : [], packedPage().catch(() => []),
  ])
  const personal = privateItems.filter((glyph) => !style || glyph.source.style === style)
  return { ...page, items: [...page.items, ...personal.slice(offset, offset + limit), ...packedItems.slice(0, limit)],
    hasMore: page.hasMore || packedItems.length > limit || offset + limit < personal.length }
}

function catalogPage(
  character: string,
  source: Exclude<CandidateSource, 'private'>,
  style: string,
  offset: number,
  limit: number,
  policy: CandidatePolicy,
): Promise<CandidatePage> {
  const key = JSON.stringify([character, source, style, offset, limit, policy]),
    hit = pages.get(key)
  if (hit && Date.now() - hit.time < 60_000) return hit.value
  const value = (async () => {
    const [fonts, library, historical] = await Promise.allSettled([
      (source === 'fonts' || source === 'all') && offset === 0
        ? fontGlyphs(character, style, '', policy)
        : Promise.resolve([]),
      source !== 'fonts'
        ? searchGlyphs({ character, style, offset, limit, ...policy,
            writing_tradition: policy.mode === 'cross-tradition' ? undefined : policy.writing_tradition,
            provenance_type: source === 'fallback' ? 'fallback' : 'original' })
        : Promise.resolve({ items: [] as Glyph[], total: 0 }),
      (source === 'original' || source === 'all') && offset === 0 ? historicalGlyphs(character, policy) : Promise.resolve([]),
    ])
    if (source === 'fonts' && fonts.status === 'rejected') throw fonts.reason
    if (source === 'original' && library.status === 'rejected' && historical.status === 'rejected') throw library.reason
    const items = [
      ...(fonts.status === 'fulfilled' ? fonts.value : []),
      ...(library.status === 'fulfilled'
        ? library.value.items.filter(
            (g) => g.provenance.type === (source === 'fallback' ? 'fallback' : 'original') && g.source.dataset !== 'Demo' &&
              (!isReviewPack(g.metadata?.pack_id) || policy.dataset === g.source.dataset) && candidateCompatible(g, policy),
          )
        : []),
      ...(historical.status === 'fulfilled' ? historical.value : []),
    ]
    const warning = [
      fonts.status === 'rejected' ? uiText("内置字体加载失败") : '',
      library.status === 'rejected' ? uiText("原帖字库未连接") : '',
    ]
      .filter(Boolean)
      .join('；')
    return {
      items: Array.from(new Map(items.map((g) => [g.variant?.id || g.id, g])).values()),
      hasMore: library.status === 'fulfilled' && offset + limit < library.value.total,
      warning,
    }
  })().catch((error) => {
    pages.delete(key)
    throw error
  })
  pages.set(key, { time: Date.now(), value })
  if (pages.size > 4096) pages.delete(pages.keys().next().value!)
  return value
}
/** Skip pages containing only excluded records rather than reporting false missing glyphs. */
export async function initialCandidates(
  character: string,
  source: CandidateSource,
  style: string,
  limit: number,
  signal?: AbortSignal,
  policy: CandidatePolicy = {},
) {
  let offset = 0
  while (true) {
    signal?.throwIfAborted()
    const page = await candidatePage(character, source, style, offset, limit, policy)
    if (page.items.length || !page.hasMore) return page
    offset += limit
  }
}
export async function resolveCharacters<T>(
  characters: string[],
  resolve: (character: string) => Promise<T>,
  progress: (done: number, total: number) => void,
  signal?: AbortSignal,
): Promise<Map<string, T>> {
  const unique = [...new Set(characters)],
    result = new Map<string, T>()
  let cursor = 0,
    done = 0,
    stopped = false
  const workers = await Promise.allSettled(
    Array.from({ length: Math.min(4, unique.length) }, async () => {
      try {
        while (cursor < unique.length && !stopped) {
          signal?.throwIfAborted()
          const character = unique[cursor++],
            value = await resolve(character)
          signal?.throwIfAborted()
          result.set(character, value)
          progress(++done, unique.length)
          await new Promise((r) => setTimeout(r, 0))
        }
      } catch (error) {
        stopped = true
        throw error
      }
    }),
  )
  const error = workers.find((w) => w.status === 'rejected')
  if (error?.status === 'rejected') throw error.reason
  return result
}
