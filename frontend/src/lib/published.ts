/** Helpers for "Sync from published": what a paste holds, and how to name each picture's fate. */

import type { SyncImageOut, SyncPreviewOut } from '../api/types.gen'

/** Words and pictures in pasted HTML (or plain text), for "Pasted 1,840 words, 7 images". */
export function pasteSummary(html: string): { words: number; images: number } {
  const doc = new DOMParser().parseFromString(html, 'text/html')
  for (const bad of doc.querySelectorAll('script, style')) bad.remove()
  // Each text node apart, so words in neighbouring paragraphs are not run together.
  const walker = doc.createTreeWalker(doc.body, NodeFilter.SHOW_TEXT)
  const pieces: string[] = []
  for (let node = walker.nextNode(); node; node = walker.nextNode()) pieces.push(node.textContent ?? '')
  const text = pieces.join(' ')
  return { words: (text.match(/[\p{L}\p{N}'’-]+/gu) ?? []).length, images: doc.querySelectorAll('img').length }
}

/** Plain text pasted without HTML, as paragraphs (so a paste from a plain editor still reads). */
export function textToHtml(text: string): string {
  const escape = (s: string) => s.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
  return text
    .split(/\n\s*\n/)
    .map((p) => p.trim())
    .filter(Boolean)
    .map((p) => `<p>${escape(p).replace(/\n/g, '<br>')}</p>`)
    .join('\n')
}

export const ACTION_LABELS: Record<SyncImageOut['action'], string> = {
  kept: 'Same picture',
  restore: 'An earlier version comes back',
  replace: 'New picture',
  add: 'Added on the platform',
  remove: 'Removed on the platform',
}

/** One line on what syncing changes, e.g. "Title, 3 paragraphs (about 4% of the words) and 2 images". */
export function previewSummary(preview: SyncPreviewOut): string {
  if (preview.unchanged) return 'Nothing to bring back: the app already has the published version.'
  const parts: string[] = []
  if (preview.title_changed) parts.push('the title')
  if (preview.subtitle_changed) parts.push('the subtitle')
  if (preview.changes.length) {
    const pct = Math.max(1, Math.round(preview.changed_share * 100))
    parts.push(`${preview.changes.length} paragraph${preview.changes.length === 1 ? '' : 's'} (about ${pct}% of the words changed)`)
  }
  const pictures = preview.images.filter((i) => i.action !== 'kept').length
  if (pictures) parts.push(`${pictures} image${pictures === 1 ? '' : 's'}`)
  const captions = preview.images.filter((i) => i.caption !== null && i.caption !== undefined).length
  if (captions) parts.push(`${captions} caption${captions === 1 ? '' : 's'}`)
  if (!parts.length) return 'Only small formatting differences.'
  const last = parts.pop()
  return `Changed on the platform: ${parts.length ? `${parts.join(', ')} and ${last}` : last}.`
}
