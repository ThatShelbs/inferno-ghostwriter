import { describe, expect, it } from 'vitest'

import { cleanInput, detectSourceKind, fromProject, hasProblem, labelFor, newDraft, previewText, skippedText, toSourceIn } from './sources'

describe('detectSourceKind', () => {
  it('tells a repo, a page and a path apart', () => {
    expect(detectSourceKind('https://github.com/me/tool')).toBe('github')
    expect(detectSourceKind('https://www.github.com/me/tool/tree/main/docs')).toBe('github')
    expect(detectSourceKind('https://x.com/dev/status/123')).toBe('web')
    expect(detectSourceKind('https://example.com/post')).toBe('web')
    expect(detectSourceKind('C:\\Users\\me\\code\\tool')).toBe('folder')
    expect(detectSourceKind('/home/me/tool')).toBe('folder')
    expect(detectSourceKind('~/code/tool')).toBe('folder')
    expect(detectSourceKind('./notebooks')).toBe('folder')
  })

  it('handles the quotes Windows adds when copying a path', () => {
    expect(cleanInput('  "C:\\Users\\me\\my tool"  ')).toBe('C:\\Users\\me\\my tool')
    expect(detectSourceKind('"C:\\Users\\me\\my tool"')).toBe('folder')
  })

  it('does not guess at anything else', () => {
    expect(detectSourceKind('')).toBeNull()
    expect(detectSourceKind('just some words')).toBeNull()
    expect(detectSourceKind('www.example.com')).toBeNull()
  })
})

describe('drafts', () => {
  it('labels each kind', () => {
    expect(labelFor('github', 'https://github.com/me/tool.git')).toBe('me/tool')
    expect(labelFor('web', 'https://www.example.com/a/b/')).toBe('example.com/a/b')
    expect(labelFor('folder', 'C:\\Users\\me\\my-tool')).toBe('my-tool')
    expect(labelFor('text', '', 'A  tweet\nabout pies')).toBe('A tweet about pies')
  })

  it('sends only what the API takes', () => {
    const draft = { ...newDraft('github', { ref: 'https://github.com/me/tool', note: ' compare ' }), check: 'ok' as const, problem: undefined }
    expect(toSourceIn(draft)).toEqual({ kind: 'github', ref: 'https://github.com/me/tool', text: '', file_id: '', role: 'auto', note: 'compare' })
    expect(toSourceIn({ ...draft, id: 'abc' }).id).toBe('abc')
  })

  it('starts from a saved post and keeps a failed source flagged', () => {
    const drafts = fromProject([
      { id: 'a1', kind: 'web', ref: 'https://x.test', text: '', file_id: '', role: 'react', note: '', label: 'x.test', status: 'error', error: 'It is gone.' },
      { id: 'b2', kind: 'text', ref: '', text: 'hi there', file_id: '', role: 'auto', note: '', label: 'hi there', status: 'ready' },
    ])
    expect(drafts.map((d) => [d.id, d.check, d.problem])).toEqual([
      ['a1', 'error', 'It is gone.'],
      ['b2', undefined, undefined],
    ])
    expect(hasProblem(drafts)).toBe(true)
    expect(fromProject(undefined)).toEqual([])
  })
})

describe('what was found', () => {
  it('summarizes a folder', () => {
    const text = previewText({ files_read: ['README.md', 'a.py'], skipped: { 'looks like secrets': 2, lockfile: 0 }, redacted: 1, characters: 900 })
    expect(text).toBe('2 files will be read · skipped: 2 looks like secrets · 1 key-like value blanked')
    expect(previewText({ files_read: [], skipped: {}, redacted: 0, characters: 1500 })).toBe('1,500 characters')
    expect(skippedText(undefined)).toBe('')
  })
})
