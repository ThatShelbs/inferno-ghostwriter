import type { RevisionOut } from '../api/types.gen'

const KIND_WORDS: Record<string, string> = {
  tweak: 'your feedback',
  rewrite: 'a rewrite',
  section: 'a section change',
  edit: 'your edit',
  title: 'a new title',
  restore: 'going back to an earlier version',
  image: 'an image change',
  reference: 'a reference change',
  sync: 'the sync from the published version',
  generate: 'regenerating the post',
  humanize: 'Humanize all',
}

/** What one step of the history changed, in a few words: "your edit", "removing an image (Diagram)". */
export function changeName(step: Pick<RevisionOut, 'kind' | 'label'>): string {
  if (step.kind === 'edit' && step.label === 'Before your edit') return KIND_WORDS.edit
  if (step.kind === 'restore' || step.kind === 'generate') return KIND_WORDS[step.kind]
  if (step.kind === 'tweak') return step.label ? `“${step.label}”` : KIND_WORDS.tweak
  return step.label.replace(/^Before /, '') || KIND_WORDS[step.kind] || 'the last change'
}
