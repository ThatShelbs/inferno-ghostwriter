import type { PostSourceOut, SourceIn, SourcePreviewOut } from '../api/types.gen'

export type SourceKind = SourceIn['kind']
export type SourceRole = NonNullable<SourceIn['role']>

export const MAX_SOURCES = 6

export const KIND_LABELS: Record<SourceKind, string> = {
  github: 'GitHub repo',
  folder: 'Folder or file',
  web: 'Web page',
  text: 'Pasted text',
  image: 'Screenshot',
}

export const ROLES: [SourceRole, string][] = [
  ['auto', 'Let the writer decide'],
  ['mine', 'I made this'],
  ['about', 'I am writing about it'],
  ['react', 'I am reacting to it'],
]

/** One source as the form holds it: what is sent, plus what the app found out about it so far. */
export interface SourceDraft extends SourceIn {
  /** Stable key for React lists (the server's id once it has one). */
  key: string
  label: string
  /** checking: asking the app to look; ok: it can be read; error: it can't (see `problem`). */
  check?: 'checking' | 'ok' | 'error'
  preview?: SourcePreviewOut
  problem?: string
}

const GITHUB = /^https?:\/\/(www\.)?github\.com\/[^/\s]+\/[^/\s]+/i
const URL_LIKE = /^https?:\/\/\S+$/i
// C:\..., \\server\share, /abs/path, ~/path, ./path, ../path
const PATH_LIKE = /^([a-zA-Z]:[\\/]|\\\\|\/|~[\\/]?|\.{1,2}[\\/])/

/** What was pasted without the quotes Windows adds when copying a path. */
export function cleanInput(raw: string): string {
  return raw
    .trim()
    .replace(/^["']+|["']+$/g, '')
    .trim()
}

/** Guess the kind of source from a pasted line; null when it is none of a repo, a page or a path. */
export function detectSourceKind(raw: string): 'github' | 'web' | 'folder' | null {
  const text = cleanInput(raw)
  if (!text) return null
  if (GITHUB.test(text)) return 'github'
  if (URL_LIKE.test(text)) return 'web'
  if (PATH_LIKE.test(text)) return 'folder'
  return null
}

export function labelFor(kind: SourceKind, ref: string, text = ''): string {
  if (kind === 'text') return text.trim().replace(/\s+/g, ' ').slice(0, 50) || 'Pasted text'
  if (kind === 'image') return 'Screenshot'
  if (kind === 'github') return ref.replace(/^https?:\/\/(www\.)?github\.com\//i, '').replace(/\.git$/, '')
  if (kind === 'web')
    return ref
      .replace(/^https?:\/\/(www\.)?/i, '')
      .replace(/\/$/, '')
      .slice(0, 80)
  return ref.split(/[\\/]/).filter(Boolean).pop() ?? ref
}

let counter = 0
export const newKey = () => `new-${Date.now()}-${counter++}`

export function newDraft(kind: SourceKind, patch: Partial<SourceIn> = {}): SourceDraft {
  const draft: SourceDraft = { key: newKey(), kind, role: 'auto', note: '', ...patch, label: '' }
  draft.label = labelFor(kind, draft.ref ?? '', draft.text ?? '')
  return draft
}

/** The sources a saved post already has, ready to edit and send back (an unchanged one keeps what was read). */
export function fromProject(sources: PostSourceOut[] | undefined): SourceDraft[] {
  return (sources ?? []).map((s) => ({
    key: s.id,
    id: s.id,
    kind: s.kind,
    ref: s.ref,
    text: s.text,
    file_id: s.file_id,
    role: s.role,
    note: s.note,
    label: s.label,
    check: s.status === 'error' ? 'error' : undefined,
    problem: s.error || undefined,
  }))
}

/** What the API takes: the form's extra fields are left out. */
export function toSourceIn(draft: SourceDraft): SourceIn {
  const { id, kind, ref, text, file_id, role, note } = draft
  return { ...(id ? { id } : {}), kind, ref: ref ?? '', text: text ?? '', file_id: file_id ?? '', role: role ?? 'auto', note: (note ?? '').trim() }
}

export const hasProblem = (sources: SourceDraft[]) => sources.some((s) => s.check === 'error')

/** "3 files skipped (looks like secrets), 12 (dependency or build folder)" */
export function skippedText(skipped: Record<string, number> | undefined): string {
  const parts = Object.entries(skipped ?? {})
    .filter(([, n]) => n > 0)
    .map(([why, n]) => `${n} ${why}`)
  return parts.join(', ')
}

/** One line on what was found, shown under a source before and after the post is written. */
export function previewText(p: Pick<SourcePreviewOut, 'files_read' | 'skipped' | 'redacted' | 'characters'>): string {
  const bits: string[] = []
  if (p.files_read.length) bits.push(`${p.files_read.length} file${p.files_read.length === 1 ? '' : 's'} will be read`)
  else if (p.characters) bits.push(`${p.characters.toLocaleString()} characters`)
  const skipped = skippedText(p.skipped)
  if (skipped) bits.push(`skipped: ${skipped}`)
  if (p.redacted) bits.push(`${p.redacted} key-like value${p.redacted === 1 ? '' : 's'} blanked`)
  return bits.join(' · ')
}
