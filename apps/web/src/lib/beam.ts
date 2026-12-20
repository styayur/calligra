import { profileCost, type VisualProfile } from './visual'
import type { Glyph } from '../types'
import { candidateCompatible, candidateCost, fontFallbackPolicy, type CandidatePolicy, type CandidateWeights } from './candidatePolicy'
import { transitionCost } from './opticalFlow'
import { neighboringCrops, sourceCrop } from './inkGeometry'
import { getVisualProfile } from './featureCache'
export interface ProfileCandidate {
  id: string
  character: string
  profile: VisualProfile
  glyph?: Glyph
  /** Already filtered by the run-specific policy in shaped text. */
  source?: Glyph['source']
  original?: Glyph
}
export interface BeamOptions {
  width: number
  variation: number
  signal?: AbortSignal
  progress?: (done: number) => void
  policy?: CandidatePolicy
  weights?: CandidateWeights
  choicesAt?: ProfileCandidate[][]
  lineStarts?: ReadonlySet<number>
  flow?: { vertical: boolean; intensity: number }
  adjacentCost?: (previous: VisualProfile, next: VisualProfile) => number
  onCost?: (cost: number) => void
}

export async function profileCandidates(character: string, glyphs: Glyph[], signal?: AbortSignal, onError?: () => void) {
  const items: ProfileCandidate[] = []
  for (const glyph of glyphs) {
    signal?.throwIfAborted()
    if (glyph.character !== character) continue
    try {
      const profile = await getVisualProfile(glyph)
      if (!profile.empty) items.push({ id: glyph.id, character, profile, glyph })
    } catch {
      onError?.()
    }
  }
  return items
}

/** Worker completion order can vary with cache hits. Walk the original
 * sequence to choose a reproducible context. */
export function referenceContext(characters: string[], candidates: Map<string, ProfileCandidate[]>) {
  const context: VisualProfile[] = []
  for (const character of new Set(characters)) {
    const first = candidates.get(character)?.[0]
    if (first) context.push(first.profile)
    if (context.length === 24) break
  }
  return context
}
interface Trace {
  id: string | null
  parent: Trace | null
}
interface State {
  cost: number
  candidate: ProfileCandidate | null
  parent: Trace | null
  recent: ProfileCandidate[]
}

function repetitionCost(candidate: ProfileCandidate, choices: ProfileCandidate[], repeats: ProfileCandidate[]) {
  if (!repeats.length) return 0
  const checksum = (item: ProfileCandidate) => (item.glyph ?? item.original)?.asset.checksum
  const used = (item: ProfileCandidate, prior: ProfileCandidate) => item.id === prior.id ||
    Boolean(checksum(item) && checksum(item) === checksum(prior))
  const count = repeats.filter((prior) => used(candidate, prior)).length
  if (!count) return 0
  const glyph = candidate.glyph ?? candidate.original
  // Prefer an unused occurrence from the same work before reusing a crop.
  // Do not reward switching fonts or datasets merely to avoid a repetition.
  const alternate = glyph?.provenance.type === 'original' && glyph.source.work && choices.some((item) => {
    const other = item.glyph ?? item.original
    return other?.provenance.type === 'original' && other.source.dataset === glyph.source.dataset &&
      other.source.work === glyph.source.work && other.source.style === glyph.source.style &&
      !repeats.some((prior) => used(item, prior))
  })
  return count / repeats.length + (alternate ? 1 : 0)
}
/** Back-pointers; O(N·B·K) expansion; last 32 glyphs constrain repetition. */
export async function selectSequence(
  characters: string[],
  candidates: Map<string, ProfileCandidate[]>,
  context: VisualProfile[],
  options: BeamOptions,
): Promise<(string | null)[]> {
  if (
    !Number.isInteger(options.width) ||
    options.width < 1 ||
    options.width > 32 ||
    !Number.isFinite(options.variation) ||
    options.variation < 0 ||
    options.variation > 1 ||
    (options.flow && (!Number.isFinite(options.flow.intensity) || options.flow.intensity < 0 || options.flow.intensity > 1))
  )
    throw new Error('Invalid beam options')
  const unary = new Map<string, number>()
  const crops = new Map<string, ReturnType<typeof sourceCrop>>()
  const pair = new Map<string, Map<string, number>>()
  let beam: State[] = [{ cost: 0, candidate: null, parent: null, recent: [] }]
  for (let i = 0; i < characters.length; i++) {
    options.signal?.throwIfAborted()
    const available = (options.choicesAt?.[i] ?? candidates.get(characters[i]) ?? [])
      .filter((c) => c.character === characters[i])
    const policy = options.policy || {}
    let choices = available.filter((c) => !c.glyph || candidateCompatible(c.glyph, policy))
    if (!choices.length && policy.font_id && policy.allow_font_fallback) {
      const fallback = fontFallbackPolicy(policy)
      choices = available.filter((c) => c.glyph?.provenance.type === 'font' && candidateCompatible(c.glyph, fallback))
    }
    // Compute lazily so a long scroll stays cancellable during scoring.
    for (const item of choices) if (!unary.has(item.id)) {
      unary.set(item.id, profileCost(item.profile, context))
      if (options.flow?.intensity) crops.set(item.id, sourceCrop(item.glyph ?? item.original))
    }
    if (pair.size >= 2048) pair.clear()
    const next: State[] = []
    for (const state of beam) {
      // Traceback needs the id, never the entire 32-glyph history.
      const parent = i ? { id: state.candidate?.id ?? null, parent: state.parent } : null
      if (!choices.length) {
        next.push({
          cost: state.cost,
          candidate: null,
          parent,
          recent: state.recent,
        })
        continue
      }
      const repeats = choices.length > 1 ? state.recent.filter((c) => c.character === characters[i]) : []
      const neighbors = state.recent.flatMap((c) => c.glyph ? [c.glyph] : [])
      const previous = options.lineStarts?.has(i) ? null : state.candidate
      const cached = previous ? pair.get(previous.id) ?? new Map<string, number>() : undefined
      if (previous && cached) pair.set(previous.id, cached)
      for (const candidate of choices) {
        let visual = .65 * unary.get(candidate.id)!
        if (previous && cached) {
          if (!cached.has(candidate.id)) {
            const flow = options.flow
            const transition = flow ? flow.intensity * transitionCost(previous.profile, candidate.profile,
              flow.vertical, previous.glyph?.source ?? previous.source, candidate.glyph?.source ?? candidate.source) : 0
            // Consecutive source impressions already carry the scribe's
            // changes of scale and weight. Discount their visual mismatch
            // without waiving policy, repetition or caller-supplied costs.
            const continuity = flow && neighboringCrops(crops.get(previous.id), crops.get(candidate.id), flow.vertical)
              ? .82 * flow.intensity : 0
            const adjacent = profileCost(candidate.profile, [previous.profile]) + transition
            cached.set(candidate.id, (visual + .35 * adjacent) * (1 - continuity) +
              .35 * (options.adjacentCost?.(previous.profile, candidate.profile) || 0))
          }
          visual = cached.get(candidate.id)!
        }
        const repetition = options.variation * repetitionCost(candidate, choices, repeats)
        next.push({
          cost: state.cost + (candidate.glyph
            ? candidateCost(candidate.glyph, visual, policy, neighbors, repetition, options.weights)
            : visual + repetition),
          candidate,
          parent,
          recent: state.recent,
        })
      }
    }
    next.sort(
      (a, b) => {
        const left = a.candidate?.id || '', right = b.candidate?.id || ''
        return a.cost - b.cost || (left < right ? -1 : left > right ? 1 : 0)
      },
    )
    beam = next.slice(0, options.width)
    for (const state of beam) {
      if (state.candidate) state.recent = [...state.recent.slice(-31), state.candidate]
    }
    if (i % 32 === 0) {
      options.progress?.(i + 1)
      await new Promise((r) => setTimeout(r, 0))
    }
  }
  const chosen = characters.length ? [beam[0].candidate?.id ?? null] : []
  options.onCost?.(beam[0].cost)
  for (let node = beam[0].parent; node; node = node.parent) chosen.push(node.id)
  options.progress?.(characters.length)
  return chosen.reverse()
}
