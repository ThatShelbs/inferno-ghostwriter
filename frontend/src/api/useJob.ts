import { useEffect, useRef, useState } from 'react'

export type JobStatus = 'idle' | 'queued' | 'running' | 'succeeded' | 'failed'

export interface Critique {
  voice: number
  tone: number
  structure: number
  humor_match: number
  education_match: number
  skimmability: number
  image_placement: number
  /** Missing on posts written before callbacks were planned. */
  callbacks?: number
  overall: number
  strengths: string[]
  issues: string[]
  revision_instructions: string[]
}

export interface JobState {
  status: JobStatus
  progress: number
  message: string
  error: string | null
  /** Streamed post text (draft, then each revision). */
  draft: string
  /** Streamed voice-profile text. */
  voice: string
  plan: Record<string, unknown> | null
  critique: Critique | null
  imagesReady: number[]
  /** How many references the references pass placed, once it has run. */
  references: { ready: number; total: number } | null
  /** The post's sources and how reading them is going, once the job has started on them (null = the post has none). */
  sources: SourceProgress[] | null
  /** What the job returned, once it succeeded. */
  result: Record<string, unknown> | null
  /** An A/B test writes two posts at once: each one's progress and draft, by position (left = Post 1). */
  lanes: Partial<Record<Lane, JobState>>
}

export interface SourceProgress {
  id: string
  kind: string
  label: string
  /** pending (being read) | ready | error */
  status: string
  files: number
  summary: string
  error: string
  warning: string
}

export type Lane = 'left' | 'right'

export const initialJobState: JobState = {
  status: 'idle',
  progress: 0,
  message: '',
  error: null,
  draft: '',
  voice: '',
  plan: null,
  critique: null,
  imagesReady: [],
  references: null,
  sources: null,
  result: null,
  lanes: {},
}

interface JobEvent {
  type: string
  data: Record<string, unknown>
}

/** Apply one server event to the job state (pure, so it is easy to test). */
export function reduceJob(state: JobState, event: JobEvent): JobState {
  const { type, data } = event
  switch (type) {
    case 'progress':
      return { ...state, status: 'running', progress: Number(data.progress ?? state.progress), message: String(data.message ?? '') }
    case 'draft_delta':
      return { ...state, draft: state.draft + String(data.text ?? '') }
    case 'draft_reset':
      return { ...state, draft: '' }
    case 'voice_delta':
      return { ...state, voice: state.voice + String(data.text ?? '') }
    case 'plan':
      return { ...state, plan: data }
    case 'critique':
      return { ...state, critique: data as unknown as Critique }
    case 'references':
      return { ...state, references: { ready: Number(data.ready ?? 0), total: Number(data.total ?? 0) } }
    case 'sources':
      return { ...state, sources: Array.isArray(data.sources) ? (data.sources as SourceProgress[]) : state.sources }
    case 'image_ready':
      return { ...state, imagesReady: [...state.imagesReady, Number(data.image_id)] }
    case 'lane': {
      const lane = data.lane as Lane
      if (lane !== 'left' && lane !== 'right') return state
      const inner = reduceJob(state.lanes[lane] ?? { ...initialJobState, status: 'running' }, {
        type: String(data.type),
        data: (data.data ?? {}) as Record<string, unknown>,
      })
      return { ...state, lanes: { ...state.lanes, [lane]: inner } }
    }
    case 'status': {
      const status = String(data.status) as JobStatus
      return {
        ...state,
        status,
        error: (data.error as string | null) ?? null,
        result: (data.result as Record<string, unknown> | null) ?? state.result,
        progress: status === 'succeeded' ? 1 : state.progress,
      }
    }
    default:
      return state
  }
}

const EVENT_TYPES = ['progress', 'draft_delta', 'draft_reset', 'voice_delta', 'plan', 'critique', 'references', 'sources', 'image_ready', 'lane', 'status']

/**
 * Follow a background job over Server-Sent Events. Events carry a sequence id, so a
 * reconnect that replays history is de-duplicated instead of doubling the draft text.
 */
export function useJob(jobId: string | null | undefined, onFinish?: (state: JobState) => void): JobState {
  // State is keyed by job id, so switching jobs starts from a clean "queued" state without a reset effect.
  const [entry, setEntry] = useState<{ id: string | null; state: JobState }>({ id: null, state: initialJobState })
  const finishRef = useRef(onFinish)
  useEffect(() => {
    finishRef.current = onFinish
  }, [onFinish])

  useEffect(() => {
    if (!jobId) return
    let lastSeq = -1
    let current: JobState = { ...initialJobState, status: 'queued' }
    const source = new EventSource(`/api/jobs/${jobId}/events`)

    const handle = (type: string) => (event: MessageEvent<string>) => {
      const seq = Number(event.lastEventId)
      if (!Number.isNaN(seq) && seq <= lastSeq) return
      lastSeq = Number.isNaN(seq) ? lastSeq : seq
      current = reduceJob(current, { type, data: JSON.parse(event.data) })
      setEntry({ id: jobId, state: current })
      if (type === 'status' && (current.status === 'succeeded' || current.status === 'failed')) {
        source.close()
        finishRef.current?.(current)
      }
    }
    EVENT_TYPES.forEach((type) => source.addEventListener(type, handle(type) as EventListener))
    return () => source.close()
  }, [jobId])

  if (!jobId) return initialJobState
  return entry.id === jobId ? entry.state : { ...initialJobState, status: 'queued' }
}
