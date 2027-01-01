import type { ImageFormatOut, ImageOut, PitchOut } from '../api/types.gen'

/** The pitches best first: usable ones by the judge's score (pitch order when not judged), ruled-out ones last. */
export function rankPitches(pitches: PitchOut[]): PitchOut[] {
  return [...pitches].sort((a, b) => Number(a.ruled_out) - Number(b.ruled_out) || (b.score ?? -1) - (a.score ?? -1) || a.index - b.index)
}

/** A judge's score as the board shows it: "7.5/10". */
export function scoreLabel(score: number): string {
  return `${Number.isInteger(score) ? score : score.toFixed(1)}/10`
}

/** How each image kind is named on its card (the server sends `kind_label`; this is the fallback). */
export const KIND_LABEL: Record<string, string> = {
  hero: 'Opening image',
  diagram: 'Diagram',
  chart: 'Chart',
  illustration: 'Illustration',
  icon: 'Icon',
  meme: 'Closing meme',
  screenshot: 'Screenshot mock',
  hands_on_viz: 'Real-data chart',
}

/** Where an image's numbers come from (`ImageOut.data_origin`). */
export type DataOrigin = 'real' | 'illustrative' | 'post_numbers' | 'sourced' | 'joke'

/**
 * The badge for each origin, the same words on the card, in Versions, in Image studio and in exports. A Real-data chart
 * is drawn by running the code above it on a real dataset; an Illustrative chart is drawn from made-up values that show
 * the idea.
 */
export const DATA_BADGES: Record<DataOrigin, { label: string; hint: string }> = {
  real: { label: 'Real data', hint: 'Drawn from real data by the code above it' },
  illustrative: { label: 'Illustrative', hint: 'Made-up values that show the idea' },
  post_numbers: { label: 'Post’s numbers', hint: 'Drawn from the numbers the post gives' },
  sourced: { label: 'Sourced data', hint: 'Researched numbers, checked against their sources' },
  joke: { label: 'Joke data', hint: 'Made-up numbers for the joke' },
}

/** The data badge of an image (or of one of its versions), or `null` when it has no numbers. */
export function dataBadge(image: { data_origin?: string | null }): { origin: DataOrigin; label: string; hint: string } | null {
  const origin = image.data_origin as DataOrigin | undefined
  return origin && origin in DATA_BADGES ? { origin, ...DATA_BADGES[origin] } : null
}

/** A chart the author can switch between a Real-data chart and an Illustrative chart (a failed first run included). */
export function isSwitchableChart(image: Pick<ImageOut, 'kind' | 'provider'>): boolean {
  if (image.provider === 'upload') return false
  if (image.kind === 'hands_on_viz') return image.provider !== 'montage'
  return image.kind === 'chart' && !['placeholder', ''].includes(image.provider)
}

/** One label everywhere: the server's, else the fallback table. */
export function kindLabel(image: Pick<ImageOut, 'kind' | 'kind_label'>): string {
  return image.kind_label || KIND_LABEL[image.kind] || image.kind
}

/**
 * The ideas board, laid out: the idea on show, then ideas not drawn yet (newest round first, best first within a
 * round), then ones already drawn, with ruled-out ideas kept apart (the board folds them away).
 */
export function boardSections(pitches: PitchOut[]): { current: PitchOut | null; fresh: PitchOut[]; tried: PitchOut[]; ruledOut: PitchOut[] } {
  const current = pitches.find((p) => p.current) ?? null
  const rest = rankPitches(pitches.filter((p) => !p.current))
  const byRound = (a: PitchOut, b: PitchOut) => (b.batch ?? 0) - (a.batch ?? 0)
  return {
    current,
    fresh: rest.filter((p) => !p.ruled_out && !p.tried).sort(byRound),
    tried: rest.filter((p) => !p.ruled_out && p.tried),
    ruledOut: rest.filter((p) => p.ruled_out),
  }
}

/** The format menu as chips: a "Suggested" group first (formats of the best untried pitches), then the rest by group. */
/** A format menu for what can make it now: meme formats only ChatGPT paints are offered (marked) while ChatGPT is
 * signed in, and left out otherwise. `models` is `useImageModels()`. */
export function forPainter(formats: ImageFormatOut[], models: readonly string[]): ImageFormatOut[] {
  const canPaint = models.includes('codex')
  return formats.filter((f) => !f.paint_only || canPaint).map((f) => (f.paint_only ? { ...f, label: `${f.label} (ChatGPT)` } : f))
}

export function formatGroups(formats: ImageFormatOut[], suggested: string[] = [], current = ''): { group: string; formats: ImageFormatOut[] }[] {
  const byId = new Map(formats.map((f) => [f.id, f]))
  const picked = suggested.map((id) => byId.get(id)).filter((f): f is ImageFormatOut => !!f && f.id !== current)
  const taken = new Set(picked.map((f) => f.id))
  const groups: { group: string; formats: ImageFormatOut[] }[] = picked.length ? [{ group: 'Suggested', formats: picked }] : []
  for (const group of [...new Set(formats.map((f) => f.group))]) {
    const items = formats.filter((f) => f.group === group && !taken.has(f.id))
    if (items.length) groups.push({ group, formats: items })
  }
  return groups
}

/** Quick steers for a redraw or a new round of ideas: one click fills the note (free: it is only words). */
export const STEER_CHIPS = ['Simpler', 'Bolder', 'Fewer words', 'Funnier', 'More technical', 'New layout'] as const

/** Add a quick steer to a note (or take it out again when it is already there). */
export function toggleSteer(note: string, chip: string): string {
  const parts = note
    .split(/\s*;\s*/)
    .map((p) => p.trim())
    .filter(Boolean)
  const has = parts.some((p) => p.toLowerCase() === chip.toLowerCase())
  return (has ? parts.filter((p) => p.toLowerCase() !== chip.toLowerCase()) : [...parts, chip]).join('; ')
}

/** The index of the version on show (Versions marks it; Undo goes back to it): the server marks it, else the newest. */
export function currentVersion(image: Pick<ImageOut, 'history'>): number {
  const marked = image.history.find((h) => h.current)
  return marked ? marked.index : image.history.length - 1
}

/** The opening image and the closing meme stay where they are; a hands-on chart stays under its code. */
export function canRemove(image: Pick<ImageOut, 'kind' | 'slot_id'>): boolean {
  return !['hero', 'meme'].includes(image.kind) && !['hero', 'meme'].includes(image.slot_id)
}

export function canMove(image: Pick<ImageOut, 'kind' | 'slot_id'>): boolean {
  return canRemove(image) && image.kind !== 'hands_on_viz'
}

/** The shapes an in-body image can take, in the author's words. */
export const ASPECT_LABEL: Record<string, string> = {
  '16:9': 'Wide 16:9',
  '3:2': 'Landscape 3:2',
  '1:1': 'Square 1:1',
  '4:5': 'Portrait 4:5',
}

/** What drawing one idea costs, said before the author clicks: it is drawn as it is (a meme is drawn by code). */
export function pickCost(room: string): string {
  return room === 'meme' ? 'Drawn by code as written: no model call.' : 'Drawn as written: one design call, no new pitching.'
}

/** What a new round costs: it pitches, draws the best few candidates and the judge picks one. */
export function roundCost(room: string): string {
  return room === 'meme'
    ? 'Pitches a new round; the best jokes are drawn by code and the judge picks one.'
    : 'Pitches a new round, draws the best few candidates and the judge picks one.'
}

/** What the author asks the room for in a new round: everything ticked is something the room should consider. */
export interface RoundAsk {
  /** Ideas on the board to riff on ("Inspire the next round"). */
  seeds: Pick<PitchOut, 'hook' | 'concept'>[]
  /** Quick steers (STEER_CHIPS). */
  steers: string[]
  /** Formats to pitch in (none = the room chooses). */
  formats: Pick<ImageFormatOut, 'id' | 'label'>[]
  /** The author's own words. */
  text: string
}

export const emptyAsk = (): RoundAsk => ({ seeds: [], steers: [], formats: [], text: '' })

const clip = (text: string, n: number) => (text.length > n ? `${text.slice(0, n - 1)}…` : text)

/**
 * The request for a new round: one format is sent as the round's format (the room pitches only in it); several are
 * named in the note, with the seeds, the steers and the author's words. The note fits the server's 500 characters.
 * The server skips the format names and seeds when it reads who should be in the picture ("Yelling at the cat" asks for
 * no cats), so change these two openings together with `_APP_TEXT` in backend/.../images/casting.py.
 */
export function roundRequest(ask: RoundAsk): { note: string; format: string | null } {
  const parts: string[] = []
  if (ask.seeds.length) {
    const seeds = ask.seeds.map((s) => `"${clip(s.hook, 120)}"${s.concept ? ` (${clip(s.concept, 100)})` : ''}`)
    parts.push(`More ideas like ${seeds.length === 1 ? 'this one' : 'these'}, each a different take: ${seeds.join('; ')}`)
  }
  if (ask.formats.length > 1) parts.push(`Pitch only in these formats: ${ask.formats.map((f) => f.label).join(', ')}`)
  parts.push(...ask.steers)
  if (ask.text.trim()) parts.push(ask.text.trim())
  return { note: parts.join('; ').slice(0, 2000), format: ask.formats.length === 1 ? ask.formats[0].id : null }
}

/** What the room will consider, in one line under the button. */
export function roundSummary(ask: RoundAsk): string {
  const items = [
    ...ask.seeds.map((s) => `ideas like “${clip(s.hook, 40)}”`),
    ...ask.formats.map((f) => f.label),
    ...ask.steers.map((s) => s.toLowerCase()),
    ...(ask.text.trim() ? ['your note'] : []),
  ]
  return items.length ? `The room will consider: ${items.join(' · ')}.` : 'Nothing ticked: the room pitches fresh ideas from your post.'
}

/**
 * Whether an Edit instruction looks like new words for the picture: quoted text, several short lines, or a request
 * about its text ("should say", "punctuation"). Then the Edit dialog points to Words, which sets them exactly. In one
 * author's history about 13 meme edits only changed the words, five in a row on one meme saying "do not alter" (LOOP.md,
 * loop 2 round 5): an edit asks a model, which can reword what it was given.
 */
export function looksLikeNewWords(text: string): boolean {
  const t = text.trim()
  if (t.length < 3) return false
  if (/["“”][^"“”]{2,}["“”]/.test(t)) return true
  if (t.split('\n').filter((line) => line.trim()).length >= 3) return true
  // What the words say, not how they look: "make the text bigger" is a layout change Words cannot make.
  return /\b(should (?:say|read)|says?|wording|reword|punctuation|spell(?:ing|ed)?|typo|lettering|(?:text|words?|caption|title) (?:to|like this|that reads))\b/i.test(
    t,
  )
}

/**
 * Whether no model can judge pictures with these settings: the Claude subscription runs Claude Code, which cannot be
 * shown pictures, so the picture judge needs ChatGPT signed in and the judge not routed to Claude. Without it every
 * image ships as the best-ranked idea, never compared or fixed (LOOP.md, loop 2 round 7: 29 opener and meme states in
 * one author's history went unjudged).
 */
export function judgeCannotSee(
  connection: string | null | undefined,
  codexSignedIn: boolean,
  judgeRoute: string | null | undefined,
  guestJudges: readonly string[] = [],
): boolean {
  // Gemini cannot be shown pictures either: ChatGPT must lead the judge (Auto or ChatGPT) or vote as a guest judge.
  const route = judgeRoute ?? 'auto'
  const codexJudges = codexSignedIn && (route === 'auto' || route === 'codex' || guestJudges.includes('codex'))
  return connection === 'subscription' && !codexJudges
}
