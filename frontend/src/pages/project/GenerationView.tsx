import { useQueryClient } from '@tanstack/react-query'
import { Check, Loader2 } from 'lucide-react'
import { useEffect } from 'react'

import { keys, useProject } from '../../api/hooks'
import type { ImageOut } from '../../api/types.gen'
import type { JobState, SourceProgress } from '../../api/useJob'
import { Article } from '../../components/Article'
import { StopButton } from '../../components/StopButton'
import { Badge, Card, ProgressBar, Spinner } from '../../components/ui'
import { cx } from '../../lib/cx'
import { kindLabel } from '../../lib/imageRoom'

const READING = 'Reading your sources'

const STEPS = [
  { label: 'Plan', until: 0.12 },
  { label: 'Draft', until: 0.45 },
  { label: 'Voice edit', until: 0.62 },
  { label: 'Sources & quotes', until: 0.7 },
  { label: 'Images', until: 0.99 },
  { label: 'Ready', until: 1.01 },
]

/** The steps shown for this job: reading the author's sources comes first, and only when the post has any. */
function stepsFor(job: Pick<JobState, 'sources'>) {
  return job.sources?.length ? [{ label: READING, until: 0.03 }, ...STEPS] : STEPS
}

function sourceLine(s: SourceProgress) {
  if (s.status === 'error') return `${s.label}: ${s.error || 'could not be read'}`
  if (s.status !== 'ready') return `${s.label}: reading…`
  const files = s.files ? ` (${s.files} file${s.files === 1 ? '' : 's'})` : ''
  return `${s.label}${files}${s.warning ? ` · ${s.warning}` : ''}`
}

/** One image slot while the post is written: a placeholder, then what the image is doing, then the image itself. */
function SlotPreview({ slot, image, job }: { slot: string; image: ImageOut | undefined; job: JobState }) {
  if (image && job.imagesReady.includes(image.id) && image.url) {
    return (
      <figure className="relative my-6 overflow-hidden rounded-xl border border-line bg-sunken font-sans">
        <img src={image.url} alt={image.alt} className="mx-auto h-auto max-h-[60vh] w-full object-contain" />
        <div className="absolute top-2 left-2">
          <Badge tone="accent">{kindLabel(image)}</Badge>
        </div>
      </figure>
    )
  }
  const stage = image ? job.imageStages[image.id] : undefined
  return (
    <div className="my-6 flex aspect-[16/7] flex-col items-center justify-center gap-2 rounded-xl border border-dashed border-line bg-sunken font-sans text-sm text-muted">
      {image && <Badge tone="accent">{kindLabel(image)}</Badge>}
      {stage ? <Spinner label={stage} /> : image ? 'Waiting for its turn' : `Image “${slot}” is created after the text`}
    </div>
  )
}

export function GenerationView({ job, projectId, jobId }: { job: JobState; projectId?: number; jobId?: string | null }) {
  const qc = useQueryClient()
  // Each image shows up as soon as it is ready (the post is fetched again for its picture).
  const project = useProject(projectId ?? 0, !!projectId)
  const ready = job.imagesReady.length
  // Once images are being drawn (their rows exist), and after each one is finished.
  const drawing = ready > 0 || Object.keys(job.imageStages).length > 0
  useEffect(() => {
    if (projectId && drawing) void qc.invalidateQueries({ queryKey: keys.project(projectId), exact: true })
  }, [qc, projectId, drawing, ready])
  const images = project.data?.images ?? []
  // The text is finished once its images are being drawn; before that a stop gives the new text up.
  const stopQuestion = drawing
    ? 'Stop drawing? The text and the images that are ready stay. You can draw the rest later.'
    : 'Stop writing? If you are regenerating a post, it goes back to how it was. A new post keeps its draft, if it has one yet.'
  const steps = stepsFor(job)
  const active = steps.findIndex((s) => job.progress < s.until)
  const critique = job.critique
  return (
    <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_20rem]">
      <Card padded={false} className="min-w-0 p-6 sm:p-10" aria-live="polite" aria-busy="true">
        {job.draft ? (
          <Article markdown={job.draft} renderImage={(slot) => <SlotPreview slot={slot} image={images.find((i) => i.slot_id === slot)} job={job} />} />
        ) : (
          <div className="flex min-h-80 flex-col items-center justify-center gap-4 text-center">
            <img src="/logo-mark.png" alt="" className="size-20 animate-pulse" />
            <p className="text-lg font-semibold">{job.message || 'Summoning the ghostwriter…'}</p>
            <p className="max-w-sm text-sm text-muted">Your draft will appear here as it is written.</p>
          </div>
        )}
      </Card>

      {/* Progress and Stop stay in view while the draft grows. */}
      <div className="order-first space-y-4 lg:sticky lg:top-4 lg:order-none lg:self-start">
        <Card className="space-y-4">
          <h2 className="font-bold">Writing your post</h2>
          <ProgressBar value={job.progress} label="Post progress" />
          <p className="text-sm text-muted">{job.message}</p>
          {jobId && <StopButton jobId={jobId} question={stopQuestion} title="Stop here" />}
          <ol className="space-y-2">
            {steps.map((step, i) => (
              <li key={step.label} className="flex items-start gap-2 text-sm">
                <span className="mt-0.5 flex size-4 shrink-0 items-center justify-center">
                  {i < active || job.status === 'succeeded' ? (
                    <Check className="size-4 text-success" aria-hidden />
                  ) : i === active ? (
                    <Loader2 className="size-4 animate-spin text-accent" aria-hidden />
                  ) : (
                    <span className="size-4 rounded-full border border-line" aria-hidden />
                  )}
                </span>
                <div className={cx(i === active ? 'font-semibold' : i > active ? 'text-muted' : '')}>
                  {step.label}
                  {step.label === 'Sources & quotes' && job.references && (
                    <span className="text-muted">
                      {' '}
                      · {job.references.ready} of {job.references.total} added
                    </span>
                  )}
                  {step.label === READING && (
                    <ul className="mt-1 space-y-0.5 text-xs font-normal text-muted">
                      {job.sources?.map((s) => (
                        <li key={s.id} className={s.status === 'error' ? 'text-danger' : ''}>
                          {sourceLine(s)}
                        </li>
                      ))}
                    </ul>
                  )}
                </div>
              </li>
            ))}
          </ol>
        </Card>
        {critique && (
          <Card className="space-y-2">
            <h2 className="font-bold">Editor’s notes</h2>
            <p className="text-sm">
              Voice match <strong>{critique.voice}/10</strong> · overall <strong>{critique.overall}/10</strong>
            </p>
            <ul className="list-disc space-y-1 pl-5 text-sm text-muted">
              {critique.revision_instructions.slice(0, 4).map((r) => (
                <li key={r}>{r}</li>
              ))}
            </ul>
          </Card>
        )}
      </div>
    </div>
  )
}
