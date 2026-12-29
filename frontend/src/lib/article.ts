import type { ImageOut } from '../api/types.gen'

/** `start`/`end` say which slice of the given Markdown a text chunk is. */
export type ArticlePart = { type: 'text'; text: string; start: number; end: number } | { type: 'image'; slot: string }

const PLACEHOLDER = /^[ \t]*\{\{image:([A-Za-z0-9_-]+)\}\}[ \t]*$/gm

/** Split post Markdown into text chunks and image slots, in order. */
export function splitArticle(markdown: string): ArticlePart[] {
  const parts: ArticlePart[] = []
  const text = (start: number, end: number) => parts.push({ type: 'text', text: markdown.slice(start, end), start, end })
  let last = 0
  for (const match of markdown.matchAll(PLACEHOLDER)) {
    const index = match.index ?? 0
    if (index > last) text(last, index)
    parts.push({ type: 'image', slot: match[1] })
    last = index + match[0].length
  }
  if (last < markdown.length) text(last, markdown.length)
  return parts.filter((p) => p.type === 'image' || p.text.trim())
}

/** Pull "# Title" and an italic subtitle line off the top of the post (`body` is the rest, to the last character). */
export function splitHeader(markdown: string): { title: string; subtitle: string; body: string } {
  const lines = markdown.replace(/^\s+/, '').split('\n')
  let title = ''
  let subtitle = ''
  let i = 0
  if (lines[0]?.startsWith('# ')) {
    title = lines[0].slice(2).trim()
    i = 1
    while (i < lines.length && !lines[i].trim()) i++
    const candidate = lines[i]?.trim() ?? ''
    if (/^\*[^*].*\*$/.test(candidate) || /^_[^_].*_$/.test(candidate)) {
      subtitle = candidate.slice(1, -1).trim()
      i++
    }
  }
  return { title, subtitle, body: lines.slice(i).join('\n') }
}

/** What a published caption says about a chart's numbers (mirrors `export/render.with_data_note`). */
const DATA_NOTES: Record<string, string> = { real: 'Drawn from real data by the code above', illustrative: 'Illustrative data' }

function withDataNote(caption: string, image: Partial<Pick<ImageOut, 'kind' | 'provider' | 'data_origin'>>): string {
  const charted = (image.kind === 'chart' || image.kind === 'hands_on_viz') && image.provider !== 'upload'
  const note = charted ? (DATA_NOTES[image.data_origin ?? ''] ?? '') : ''
  const lower = caption.toLowerCase()
  if (!note || lower.includes(note.toLowerCase()) || (image.data_origin === 'illustrative' && lower.includes('illustrative'))) return caption
  if (!caption) return note
  return `${caption}${/[.!?]$/.test(caption) ? '' : '.'} ${note}`
}

/** Caption, then where a chart's numbers come from, then the credit, as the export prints it. */
export function fullCaption(image: Pick<ImageOut, 'caption' | 'credit'> & Partial<Pick<ImageOut, 'kind' | 'provider' | 'data_origin'>>): string {
  const caption = withDataNote(image.caption.trim(), image)
  const credit = image.credit.trim()
  if (!credit || caption.toLowerCase().includes(credit.toLowerCase())) return caption
  if (!caption) return credit
  return `${caption}${/[.!?;]$/.test(caption) ? ' ' : '; '}${credit}`
}
