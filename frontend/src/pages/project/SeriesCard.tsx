import { ArrowLeft, ArrowRight, Layers, Sparkles } from 'lucide-react'
import { useState } from 'react'
import { Link, useNavigate } from 'react-router'

import { errorText } from '../../api/client'
import { useNextPart, useProjectMutations, useSeries, useSeriesMutations } from '../../api/hooks'
import type { NextPartCreated, ProjectOut, SeriesLink, SeriesPartOut } from '../../api/types.gen'
import { useJob } from '../../api/useJob'
import { Button, Card, Dialog, Field, Input, Notice, ProgressBar, Textarea } from '../../components/ui'
import { kindLabel, MAX_PARTS } from '../../lib/series'

/** The post's place in its series, and the way to the next post. */
export function SeriesCard({ project, busy }: { project: ProjectOut; busy: boolean }) {
  const link = project.series
  const [nextOpen, setNextOpen] = useState(false)
  const { removePart } = useSeriesMutations(link?.id)
  const navigate = useNavigate()
  const written = !!project.markdown.trim()
  return (
    <Card className="space-y-3">
      {link ? (
        <>
          <div>
            <p className="text-xs font-semibold tracking-wide text-muted uppercase">
              {kindLabel(link.kind)} · Part {link.position} of {link.count}
            </p>
            <Link to={`/series/${link.id}`} className="font-bold hover:underline">
              {link.title}
            </Link>
          </div>
          <div className="flex flex-wrap gap-2">
            {link.prev_id && (
              <Button size="sm" variant="ghost" icon={<ArrowLeft className="size-4" />} onClick={() => navigate(`/projects/${link.prev_id}`)}>
                Part {link.position - 1}
              </Button>
            )}
            {link.next_id && (
              <Button size="sm" variant="ghost" icon={<ArrowRight className="size-4" />} onClick={() => navigate(`/projects/${link.next_id}`)}>
                Part {link.position + 1}
              </Button>
            )}
          </div>
        </>
      ) : (
        <div>
          <h2 className="font-bold">Series</h2>
          <p className="text-sm text-muted">Write the next post after this one: it becomes part 1 of a new series.</p>
        </div>
      )}
      {written && (!link || (!link.next_id && link.count < MAX_PARTS)) && (
        <Button size="sm" variant="secondary" icon={<Sparkles className="size-4" />} disabled={busy} onClick={() => setNextOpen(true)}>
          {link ? 'Write the next post in this series' : 'Start a series from this post'}
        </Button>
      )}
      {link && (
        <Button
          size="sm"
          variant="ghost"
          icon={<Layers className="size-4" />}
          disabled={busy}
          loading={removePart.isPending}
          onClick={() =>
            window.confirm(written ? `Take this post out of "${link.title}"? It stays on your Posts page.` : `Delete this planned part of "${link.title}"?`) &&
            removePart.mutate(project.id, { onSuccess: () => !written && navigate(`/series/${link.id}`) })
          }
        >
          {written ? 'Remove from series' : 'Delete this planned part'}
        </Button>
      )}
      {removePart.error && <Notice tone="error">{errorText(removePart.error)}</Notice>}
      {nextOpen && <NextPartDialog project={project} link={link ?? null} onClose={() => setNextOpen(false)} />}
    </Card>
  )
}

/** Plan the next part (one model call), look at it, then write it now or keep it for later. */
export function NextPartDialog({ project, link, onClose }: { project: ProjectOut; link: SeriesLink | null; onClose: () => void }) {
  const next = useNextPart(project.id)
  const [created, setCreated] = useState<NextPartCreated | null>(null)
  const [note, setNote] = useState('')
  const job = useJob(created?.job_id)
  const planned = job.status === 'succeeded'
  const { data: series } = useSeries(planned ? created?.series_id : null)
  const part = series?.parts.find((p) => p.project_id === created?.project_id)
  return (
    <Dialog open onClose={onClose} title={link ? `Part ${link.count + 1} of ${link.title}` : 'The next post'} wide>
      {!created ? (
        <form
          className="space-y-4"
          onSubmit={(e) => {
            e.preventDefault()
            next.mutate({ note }, { onSuccess: setCreated })
          }}
        >
          <p className="text-sm text-muted">
            {link
              ? 'Plans the part after the last one from what the series has covered: what it teaches next, the jokes and ideas it brings back, and what it leaves alone.'
              : 'Starts a series with this post as part 1 and plans part 2 to build on it. Nothing is written until you say so.'}
          </p>
          <Field label="Steer it (optional)" hint="Where should it go next? Leave empty to let the series decide." htmlFor="next-note">
            <Textarea id="next-note" rows={3} value={note} maxLength={2000} onChange={(e) => setNote(e.target.value)} />
          </Field>
          {next.error && <Notice tone="error">{errorText(next.error)}</Notice>}
          <div className="flex justify-end gap-2">
            <Button variant="ghost" onClick={onClose}>
              Cancel
            </Button>
            <Button type="submit" loading={next.isPending} icon={<Sparkles className="size-4" />}>
              Plan the next part
            </Button>
          </div>
        </form>
      ) : job.status === 'failed' ? (
        <Notice tone="error" title="The next part could not be planned">
          {job.error ?? 'Something went wrong.'}
        </Notice>
      ) : !planned || !part ? (
        <ProgressBar value={job.progress} label={job.message || 'Planning the next part…'} />
      ) : (
        <PlannedPart key={part.project_id} seriesId={created.series_id} part={part} onClose={onClose} />
      )}
    </Dialog>
  )
}

function PlannedPart({ seriesId, part, onClose }: { seriesId: number; part: SeriesPartOut; onClose: () => void }) {
  const navigate = useNavigate()
  const { updatePart, removePart } = useSeriesMutations(seriesId)
  const generate = useProjectMutations(part.project_id).generate
  const [title, setTitle] = useState(part.plan.title || part.title)
  const [brief, setBrief] = useState(part.plan.brief ?? '')
  const changed = title !== (part.plan.title || part.title) || brief !== (part.plan.brief ?? '')
  const save = (then: () => void) =>
    changed ? updatePart.mutate({ projectId: part.project_id, plan: { ...part.plan, title, brief } }, { onSuccess: then }) : then()
  const error = updatePart.error ?? generate.error ?? removePart.error
  return (
    <div className="space-y-4">
      <Field label="Title" htmlFor="next-title">
        <Input id="next-title" value={title} maxLength={200} onChange={(e) => setTitle(e.target.value)} />
      </Field>
      <Field label="Brief" htmlFor="next-brief">
        <Textarea id="next-brief" rows={5} value={brief} onChange={(e) => setBrief(e.target.value)} />
      </Field>
      {!!part.plan.covers?.length && <p className="text-sm text-muted">Covers: {part.plan.covers.join('; ')}</p>}
      {!!part.plan.callbacks?.length && <p className="text-sm text-muted">Brings back: {part.plan.callbacks.join('; ')}</p>}
      {error && <Notice tone="error">{errorText(error)}</Notice>}
      <div className="flex flex-wrap justify-end gap-2">
        <Button variant="ghost" loading={removePart.isPending} onClick={() => removePart.mutate(part.project_id, { onSuccess: onClose })}>
          Discard
        </Button>
        <Button variant="secondary" loading={updatePart.isPending && !generate.isPending} onClick={() => save(() => navigate(`/series/${seriesId}`))}>
          Save for later
        </Button>
        <Button
          icon={<Sparkles className="size-4" />}
          loading={generate.isPending}
          disabled={!title.trim()}
          onClick={() => save(() => generate.mutate(undefined, { onSuccess: (job) => navigate(`/projects/${part.project_id}?job=${job.id}`) }))}
        >
          Write it now
        </Button>
      </div>
    </div>
  )
}
