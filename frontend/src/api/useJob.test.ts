import { act, renderHook } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'

import { checkJob, initialJobState, LOST_JOB, reduceJob, RETRY_DELAYS, useJob } from './useJob'

describe('reduceJob', () => {
  it('keeps the progress of each series part apart', () => {
    let state = reduceJob(initialJobState, { type: 'part', data: { project_id: 7, position: 1, status: 'writing', progress: 0.3, message: 'Drafting' } })
    state = reduceJob(state, { type: 'part', data: { project_id: 8, position: 2, status: 'queued', progress: 0, message: '' } })
    state = reduceJob(state, { type: 'part', data: { project_id: 7, status: 'written', progress: 1 } })
    expect(state.parts[7]).toMatchObject({ position: 1, status: 'written', progress: 1 })
    expect(state.parts[8].status).toBe('queued')
    expect(reduceJob(state, { type: 'part', data: {} })).toBe(state)
  })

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

const noWait = () => Promise.resolve()
const reply = (status: number, body: unknown = {}) => Promise.resolve(new Response(JSON.stringify(body), { status }))

describe('checkJob (after the event stream drops)', () => {
  it('reports a job the server no longer knows as lost', async () => {
    expect(await checkJob('j', () => reply(404), [1, 1], noWait)).toEqual({ kind: 'lost' })
  })

  it('retries while the server is down, then gives up', async () => {
    const fetchJob = vi.fn(() => Promise.reject(new TypeError('Failed to fetch')))
    expect(await checkJob('j', fetchJob, [1, 2, 4], noWait)).toEqual({ kind: 'lost' })
    expect(fetchJob).toHaveBeenCalledTimes(3)
  })

  it('resumes a running job and finishes an ended one', async () => {
    let calls = 0
    const fetchJob = () => (++calls === 1 ? Promise.reject(new TypeError('down')) : reply(200, { status: 'running', progress: 0.4 }))
    expect(await checkJob('j', fetchJob, [1, 1], noWait)).toEqual({ kind: 'resume' })
    const ended = { status: 'failed', error: 'Interrupted', result: null, progress: 0.4 }
    expect(await checkJob('j', () => reply(200, ended), [1], noWait)).toEqual({ kind: 'status', data: ended })
  })
})

class FakeSource {
  static last: FakeSource | null = null
  onerror: (() => void) | null = null
  closed = false
  listeners: Record<string, (event: MessageEvent<string>) => void> = {}
  url: string
  constructor(url: string) {
    this.url = url
    FakeSource.last = this
  }
  addEventListener(type: string, fn: (event: MessageEvent<string>) => void) {
    this.listeners[type] = fn
  }
  close() {
    this.closed = true
  }
  send(type: string, seq: number, data: unknown) {
    this.listeners[type]?.({ lastEventId: String(seq), data: JSON.stringify(data) } as MessageEvent<string>)
  }
}

describe('useJob', () => {
  afterEach(() => {
    vi.useRealTimers()
    vi.unstubAllGlobals()
  })

  it('fails with a clear message, instead of spinning forever, when the server lost the job', async () => {
    vi.useFakeTimers()
    vi.stubGlobal('EventSource', FakeSource)
    vi.stubGlobal(
      'fetch',
      vi.fn(() => reply(404)),
    )
    const finished = vi.fn()
    const { result } = renderHook(() => useJob('abc', finished))
    const source = FakeSource.last!
    act(() => source.send('progress', 0, { progress: 0.3, message: 'Judging' }))
    expect(result.current.message).toBe('Judging')

    act(() => source.onerror?.())
    expect(source.closed).toBe(true)
    await act(async () => {
      await vi.advanceTimersByTimeAsync(RETRY_DELAYS[0])
    })
    expect(result.current.status).toBe('failed')
    expect(result.current.error).toBe(LOST_JOB)
    expect(finished).toHaveBeenCalledWith(expect.objectContaining({ status: 'failed', error: LOST_JOB }))
  })

  it('listens again from where it left off when the job is still running', async () => {
    vi.useFakeTimers()
    vi.stubGlobal('EventSource', FakeSource)
    vi.stubGlobal(
      'fetch',
      vi.fn(() => reply(200, { status: 'running', progress: 0.5 })),
    )
    const { result } = renderHook(() => useJob('abc'))
    const first = FakeSource.last!
    act(() => first.send('image_progress', 3, { image_id: 7, message: 'Drawing 2 candidates' }))
    expect(result.current.imageStages).toEqual({ 7: 'Drawing 2 candidates' })

    act(() => first.onerror?.())
    await act(async () => {
      await vi.advanceTimersByTimeAsync(RETRY_DELAYS[0])
    })
    const second = FakeSource.last!
    expect(second).not.toBe(first)
    expect(second.url).toBe('/api/jobs/abc/events?after=3')
    act(() => second.send('image_ready', 4, { image_id: 7 }))
    expect(result.current.imagesReady).toEqual([7])
    expect(result.current.imageStages).toEqual({})
  })
})
