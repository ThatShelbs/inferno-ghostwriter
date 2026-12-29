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
  /** What each image being drawn is doing right now ("Judging"), by image id; dropped once it is ready. */
  imageStages: Record<number, string>
  /** How many references the references pass placed, once it has run. */
  references: { ready: number; total: number } | null
  /** The post's sources and how reading them is going, once the job has started on them (null = the post has none). */
  sources: SourceProgress[] | null
  /** What the job returned, once it succeeded. */
  result: Record<string, unknown> | null
  /** An A/B test writes two posts at once: each one's progress and draft, by position (left = Post 1). */
  lanes: Partial<Record<Lane, JobState>>
  /** A series writes several posts: each part's progress, by post id. */
  parts: Record<number, PartProgress>
}

export interface PartProgress {
  project_id: number
  position: number
  title: string
  /** waiting | writing | written | failed | skipped */
  status: string
  progress: number
  message: string
  job_id?: string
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
  imageStages: {},
  references: null,
  sources: null,
  result: null,
  lanes: {},
  parts: {},
}

/** The author stopped this job (it ends as failed, but nothing went wrong). */
export const isStopped = (state: Pick<JobState, 'status' | 'result'>) => state.status === 'failed' && state.result?.stopped === true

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
    case 'image_ready': {
      const id = Number(data.image_id)
      const { [id]: _done, ...stages } = state.imageStages
      return { ...state, imagesReady: [...state.imagesReady, id], imageStages: stages }
    }
    case 'image_progress':
      return { ...state, imageStages: { ...state.imageStages, [Number(data.image_id)]: String(data.message ?? '') } }
    case 'lane': {
      const lane = data.lane as Lane
      if (lane !== 'left' && lane !== 'right') return state
      const inner = reduceJob(state.lanes[lane] ?? { ...initialJobState, status: 'running' }, {
        type: String(data.type),
        data: (data.data ?? {}) as Record<string, unknown>,
      })
      return { ...state, lanes: { ...state.lanes, [lane]: inner } }
    }
    case 'part': {
      const id = Number(data.project_id)
      if (!id) return state
      return { ...state, parts: { ...state.parts, [id]: { ...state.parts[id], ...(data as unknown as PartProgress) } } }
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

const EVENT_TYPES = [
  'progress',
  'draft_delta',
  'draft_reset',
  'voice_delta',
  'plan',
  'critique',
  'references',
  'sources',
  'image_ready',
  'image_progress',
  'lane',
  'part',
  'status',
]

export const LOST_JOB = 'Lost track of this job. The server may have restarted.'

/** How long to wait before each status check after the event stream drops (then give up). */
export const RETRY_DELAYS = [1000, 2000, 4000, 8000]

interface JobSnapshot {
  status: string
  error: string | null
  result: Record<string, unknown> | null
  progress: number
}

/**
 * After the event stream drops, ask the server what became of the job, a few times with backoff:
 * `resume` (still running: listen again), `status` (it ended: here is how) or `lost` (gone, or the server never answered).
 */
export async function checkJob(
  jobId: string,
  fetchJob: (id: string) => Promise<Response> = (id) => fetch(`/api/jobs/${id}`),
  delays: number[] = RETRY_DELAYS,
  wait: (ms: number) => Promise<void> = (ms) => new Promise((resolve) => setTimeout(resolve, ms)),
): Promise<{ kind: 'resume' } | { kind: 'status'; data: JobSnapshot } | { kind: 'lost' }> {
  for (const delay of delays) {
    await wait(delay)
    let response: Response
    try {
      response = await fetchJob(jobId)
    } catch {
      continue // the server is not answering yet (restarting?): try again
    }
    if (response.status === 404) return { kind: 'lost' }
    if (!response.ok) continue
    const job = (await response.json()) as JobSnapshot
    if (job.status === 'succeeded' || job.status === 'failed') return { kind: 'status', data: job }
    return { kind: 'resume' }
  }
  return { kind: 'lost' }
}

/**
 * Follow a background job over Server-Sent Events. Events carry a sequence id, so a
 * reconnect that replays history is de-duplicated instead of doubling the draft text.
 *
 * If the stream drops, the job's status is checked a few times with backoff: a running job is followed again, an
 * ended one finishes, and one the server no longer knows (it restarted) fails with `LOST_JOB`, so nothing spins forever.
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
    let source: EventSource | null = null
    let stopped = false

    const apply = (type: string, data: Record<string, unknown>) => {
      current = reduceJob(current, { type, data })
      setEntry({ id: jobId, state: current })
      if (type === 'status' && (current.status === 'succeeded' || current.status === 'failed')) {
        stopped = true
        source?.close()
        finishRef.current?.(current)
      }
    }

    const handle = (type: string) => (event: MessageEvent<string>) => {
      const seq = Number(event.lastEventId)
      if (!Number.isNaN(seq) && seq <= lastSeq) return
      lastSeq = Number.isNaN(seq) ? lastSeq : seq
      apply(type, JSON.parse(event.data))
    }

    const listen = () => {
      // `after` skips the events already seen (the server replays the rest).
      source = new EventSource(lastSeq >= 0 ? `/api/jobs/${jobId}/events?after=${lastSeq}` : `/api/jobs/${jobId}/events`)
      EVENT_TYPES.forEach((type) => source?.addEventListener(type, handle(type) as EventListener))
      source.onerror = () => {
        // The browser would retry on its own forever; check the job instead.
        source?.close()
        if (stopped) return
        void checkJob(jobId).then((outcome) => {
          if (stopped) return
          if (outcome.kind === 'resume') listen()
          else if (outcome.kind === 'status') apply('status', outcome.data as unknown as Record<string, unknown>)
          else apply('status', { status: 'failed', error: LOST_JOB })
        })
      }
    }
    listen()
    return () => {
      stopped = true
      source?.close()
    }
  }, [jobId])

  if (!jobId) return initialJobState
  return entry.id === jobId ? entry.state : { ...initialJobState, status: 'queued' }
}
