import type { SeriesKindOut, SeriesPartOut, SeriesPartPlan } from '../api/types.gen'

export type SeriesKind = SeriesKindOut['id']
export type BuildMode = 'linear' | 'parallel'

export const MAX_PARTS = 10
export const MIN_PARTS = 2

/** Shown before the catalog loads (and in tests): the server's `series.kinds` is the source of truth. */
export const FALLBACK_KINDS: SeriesKindOut[] = [
  {
    id: 'progression',
    label: 'Progression',
    hint: 'Each part builds on the last and gets more advanced: 101, 102, 103, then 201.',
    example: 'Data visualization 101, 102, 201',
    default_build_mode: 'linear',
  },
  {
    id: 'recurring',
    label: 'Recurring',
    hint: 'The same recipe, a new subject each time: the same build in Seaborn, then Matplotlib, then Altair.',
    example: 'Building AI visualizations with each Python package',
    default_build_mode: 'parallel',
  },
  {
    id: 'chapters',
    label: 'Chapters',
    hint: 'One story or argument told in order, like a mini book.',
    example: 'Owning your career path in AI/ML',
    default_build_mode: 'linear',
  },
]

export const BUILD_MODES: [BuildMode, string, string][] = [
  [
    'linear',
    'One after another',
    'Each part is written after the one before it and reads it first, so jokes, quotes and ideas come back on purpose and nothing repeats. Slower.',
  ],
  ['parallel', 'Several at once', 'Up to three parts at a time, each from the outline. Faster; parts rely on the plan to stay apart.'],
]

export const PART_STATES: Record<SeriesPartOut['state'], { label: string; tone: 'neutral' | 'accent' | 'success' | 'danger' }> = {
  planned: { label: 'Planned', tone: 'neutral' },
  writing: { label: 'Writing…', tone: 'accent' },
  written: { label: 'Written', tone: 'success' },
  error: { label: 'Needs attention', tone: 'danger' },
}

/** "Part 2 · 102" */
export function partLabel(part: Pick<SeriesPartOut, 'position' | 'plan'>): string {
  return [`Part ${part.position}`, part.plan.level].filter(Boolean).join(' · ')
}

/** Parts a "Write all" would write (everything not written and not being written). */
export function unwritten(parts: SeriesPartOut[]): SeriesPartOut[] {
  return parts.filter((p) => p.state === 'planned' || p.state === 'error')
}

/** The rough cost of writing several parts, said plainly before the author starts. */
export function costNote(count: number): string {
  if (count <= 1) return 'This writes one full post with its images.'
  return `This writes ${count} full posts with their images: about ${count} times the cost of one post.`
}

/** A comma-separated text box back to a clean list. */
export function toList(text: string): string[] {
  return text
    .split('\n')
    .map((s) => s.replace(/^[-*•]\s*/, '').trim())
    .filter(Boolean)
}

export const emptyPlan: SeriesPartPlan = {
  title: '',
  level: '',
  subject: '',
  brief: '',
  covers: [],
  avoids: [],
  key_concepts: [],
  callbacks: [],
  setups: [],
  examples: [],
  article_type: 'auto',
  education: null,
}

/** Move one id up or down in a list (the order a reorder request sends). */
export function moved(ids: number[], id: number, direction: -1 | 1): number[] {
  const i = ids.indexOf(id)
  const j = i + direction
  if (i < 0 || j < 0 || j >= ids.length) return ids
  const out = [...ids]
  ;[out[i], out[j]] = [out[j], out[i]]
  return out
}

/** "Progression", "Recurring", "Chapters" without waiting for the kinds endpoint. */
export function kindLabel(kind: string): string {
  return FALLBACK_KINDS.find((k) => k.id === kind)?.label ?? 'Series'
}
