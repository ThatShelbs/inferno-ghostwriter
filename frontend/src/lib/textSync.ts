import type { JobState } from '../api/useJob'

export interface TextSyncNote {
  tone: 'success' | 'warn' | 'info'
  text: string
}

/**
 * What a finished image job (redraw, Replace, a picked finalist, a restored version, Words, Image studio, a chart switch)
 * did to the text around the image: a note to show, or null when it changed nothing.
 */
export function textSyncNote(state: Pick<JobState, 'result'>, undo = 'Use “Undo last change”.'): TextSyncNote | null {
  const result = state.result ?? {}
  if (result.text_error) return { tone: 'warn', text: String(result.text_error) }
  if (result.text_skipped) return skippedNote(String(result.text_skipped))
  if (Number(result.text_edits ?? 0) > 0) {
    const summary = String(result.text_summary ?? '').trim()
    return { tone: 'success', text: `${summary || 'The text around it was updated to match.'} Not right? ${undo}` }
  }
  return null
}

/** The quiet note when the text was not checked because the post is being rewritten (``text_skipped``). */
export function skippedNote(text: string): TextSyncNote | null {
  return text ? { tone: 'info', text } : null
}
