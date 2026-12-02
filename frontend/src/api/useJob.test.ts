import { describe, expect, it } from 'vitest'

import { initialJobState, reduceJob } from './useJob'

describe('reduceJob', () => {
  it('streams draft text, resets on revision, and finishes', () => {
    let state = reduceJob(initialJobState, { type: 'progress', data: { progress: 0.2, message: 'Writing' } })
    state = reduceJob(state, { type: 'draft_delta', data: { text: '# Hello' } })
    state = reduceJob(state, { type: 'draft_delta', data: { text: ' world' } })
    expect(state.draft).toBe('# Hello world')
    expect(state.status).toBe('running')
    expect(state.message).toBe('Writing')

    state = reduceJob(state, { type: 'draft_reset', data: {} })
    expect(state.draft).toBe('')

    state = reduceJob(state, { type: 'status', data: { status: 'succeeded', error: null } })
    expect(state.status).toBe('succeeded')
    expect(state.progress).toBe(1)
  })

  it('tracks how reading the sources is going, and ignores a malformed event', () => {
    expect(initialJobState.sources).toBeNull()
    const one = { id: 'a', kind: 'github', label: 'o/r', status: 'pending', files: 0, summary: '', error: '', warning: '' }
    let state = reduceJob(initialJobState, { type: 'sources', data: { sources: [one] } })
    expect(state.sources).toEqual([one])
    state = reduceJob(state, { type: 'sources', data: { sources: [{ ...one, status: 'ready', files: 12 }] } })
    expect(state.sources?.[0]).toMatchObject({ status: 'ready', files: 12 })
    expect(reduceJob(state, { type: 'sources', data: {} }).sources).toEqual(state.sources)
  })

  it('records failures, critiques and finished images', () => {
    let state = reduceJob(initialJobState, { type: 'critique', data: { voice: 7, overall: 8 } })
    state = reduceJob(state, { type: 'references', data: { ready: 4, total: 5 } })
    state = reduceJob(state, { type: 'image_ready', data: { image_id: 4 } })
    state = reduceJob(state, { type: 'status', data: { status: 'failed', error: 'Rate limited' } })
    expect(state.critique?.voice).toBe(7)
    expect(state.imagesReady).toEqual([4])
    expect(state.references).toEqual({ ready: 4, total: 5 })
    expect(state.status).toBe('failed')
    expect(state.error).toBe('Rate limited')
  })

  it('ignores unknown events', () => {
    expect(reduceJob(initialJobState, { type: 'mystery', data: {} })).toBe(initialJobState)
  })
})
