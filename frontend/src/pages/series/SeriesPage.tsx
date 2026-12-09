import { ArrowDown, ArrowUp, Flame, ListPlus, Pencil, RefreshCw, Square, Trash2 } from 'lucide-react'
import { useState } from 'react'
import { Link, useNavigate, useParams, useSearchParams } from 'react-router'
import { useQueryClient } from '@tanstack/react-query'

import { errorText } from '../../api/client'
import { keys, useProjectMutations, useSeries, useSeriesMutations } from '../../api/hooks'
import type { SeriesOut, SeriesPartOut } from '../../api/types.gen'
import { useJob, type PartProgress } from '../../api/useJob'
import { Badge, Button, Card, Notice, PageHeader, ProgressBar, Spinner } from '../../components/ui'
import { cx } from '../../lib/cx'
import { BUILD_MODES, FALLBACK_KINDS, PART_STATES, costNote, moved, partLabel, unwritten, type BuildMode } from '../../lib/series'
import { PartEditDialog, SeriesEditDialog } from './SeriesDialogs'
import { SeriesSideCards } from './SeriesSideCards'

/** One series: its parts in order, the plan behind each, and writing them (all at once or one by one). */
export function SeriesPage() {
  const id = Number(useParams().id)
  const navigate = useNavigate()
  const qc = useQueryClient()
  const [params, setParams] = useSearchParams()
  const { data: series, isLoading, error } = useSeries(id)
  const mutations = useSeriesMutations(id)
  // The job this page follows: one it started, one in the address (from New series), or the series' own running job.
  const jobId = params.get('job') ?? (series && series.status !== 'idle' ? series.job_id : null)
  const refresh = () => {
    void qc.invalidateQueries({ queryKey: keys.series(id) })
    void qc.invalidateQueries({ queryKey: keys.seriesList })
    void qc.invalidateQueries({ queryKey: keys.projects })
  }
  const job = useJob(jobId, () => {
    refresh()
    setParams({}, { replace: true })
  })
  const follow = (next: string) => setParams({ job: next }, { replace: true })
  const [editing, setEditing] = useState<SeriesPartOut | null>(null)
  const [editSeries, setEditSeries] = useState(false)

  if (isLoading) return <Spinner />
  if (error || !series) return <Notice tone="error">{error ? errorText(error) : 'Series not found.'}</Notice>

  const running = job.status === 'queued' || job.status === 'running'
  const planning = series.status === 'planning' || (running && !Object.keys(job.parts).length && series.status !== 'writing')
  const writing = series.status === 'writing'
  const busy = running || series.status !== 'idle'
  return (
    <>
      <PageHeader
        title={series.title || 'Untitled series'}
        subtitle={series.description || series.brief}
        actions={
          <Button variant="secondary" icon={<Pencil className="size-4" />} onClick={() => setEditSeries(true)}>
            Edit series
          </Button>
        }
      />
      <div className="grid gap-6 xl:grid-cols-[1fr_22rem]">
        <div className="space-y-5">
          {planning && running && (
            <Card>
              <ProgressBar value={job.progress} label={job.message || 'Planning the series'} />
            </Card>
          )}
          {job.status === 'failed' && job.error && <Notice tone="error">{job.error}</Notice>}
          <WriteBar series={series} busy={busy} writing={writing} onJob={follow} />
          {series.parts.length === 0 && !planning ? (
            <Card>
              <p className="text-muted">No parts yet. Plan the outline, or add a part.</p>
            </Card>
          ) : (
            <ol className="space-y-3" aria-label="Parts">
              {series.parts.map((part) => (
                <PartRow
                  key={part.project_id}
                  series={series}
                  part={part}
                  live={job.parts[part.project_id]}
                  busy={busy}
                  onEdit={() => setEditing(part)}
                  onWritten={(next) => navigate(`/projects/${part.project_id}?job=${next}`)}
                />
              ))}
            </ol>
          )}
        </div>
        <SeriesSideCards series={series} busy={busy} onDeleted={() => navigate('/series')} />
      </div>
      {editing && (
        <PartEditDialog
          part={editing}
          onClose={() => setEditing(null)}
          onSave={(plan) => mutations.updatePart.mutate({ projectId: editing.project_id, plan }, { onSuccess: () => setEditing(null) })}
          saving={mutations.updatePart.isPending}
          error={mutations.updatePart.error}
        />
      )}
      {editSeries && <SeriesEditDialog series={series} onClose={() => setEditSeries(false)} />}
    </>
  )
}

function WriteBar({ series, busy, writing, onJob }: { series: SeriesOut; busy: boolean; writing: boolean; onJob: (jobId: string) => void }) {
  const mutations = useSeriesMutations(series.id)
  const [mode, setMode] = useState<BuildMode>(series.build_mode)
  const todo = unwritten(series.parts)
  const written = series.parts.filter((p) => p.state === 'written').length
  const write = () => {
    if (todo.length >= 3 && !window.confirm(`${costNote(todo.length)} Write them now?`)) return
    mutations.write.mutate({ mode }, { onSuccess: (job) => onJob(job.id) })
  }
  const replan = () => {
    const planned = series.parts.filter((p) => p.state === 'planned').length
    if (planned && !window.confirm(`Plan the unwritten parts again? The ${planned} planned part${planned > 1 ? 's' : ''} you have now will be replaced.`))
      return
    mutations.plan.mutate('', { onSuccess: (data) => data.job_id && onJob(data.job_id) })
  }
  const error = mutations.write.error ?? mutations.plan.error ?? mutations.next.error ?? mutations.stop.error
  return (
    <Card className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h2 className="text-lg font-bold">
            {written} of {series.parts.length} parts written
          </h2>
          <p className="text-sm text-muted">{FALLBACK_KINDS.find((k) => k.id === series.kind)?.hint}</p>
        </div>
        <div className="flex flex-wrap gap-2">
          <Button
            variant="ghost"
            size="sm"
            icon={<ListPlus className="size-4" />}
            disabled={busy || series.parts.length >= 10}
            loading={mutations.next.isPending}
            onClick={() => mutations.next.mutate({}, { onSuccess: (data) => onJob(data.job_id) })}
          >
            Plan one more part
          </Button>
          <Button variant="ghost" size="sm" icon={<RefreshCw className="size-4" />} disabled={busy} loading={mutations.plan.isPending} onClick={replan}>
            {series.parts.length ? 'Re-plan unwritten parts' : 'Plan the outline'}
          </Button>
        </div>
      </div>
      {series.error && !busy && <Notice tone="warn">{series.error}</Notice>}
      {writing ? (
        <div className="flex flex-wrap items-center gap-3">
          <Badge tone="flame">Writing…</Badge>
          <Button
            variant="secondary"
            size="sm"
            icon={<Square className="size-4" />}
            disabled={series.stop_requested}
            loading={mutations.stop.isPending}
            onClick={() => mutations.stop.mutate()}
          >
            {series.stop_requested ? 'Stopping after the parts in progress' : 'Stop after this part'}
          </Button>
        </div>
      ) : (
        todo.length > 0 && (
          <div className="space-y-3">
            <div className="grid gap-2 sm:grid-cols-2" role="radiogroup" aria-label="How to write them">
              {BUILD_MODES.map(([value, title, hint]) => (
                <button
                  key={value}
                  type="button"
                  role="radio"
                  aria-checked={mode === value}
                  onClick={() => setMode(value)}
                  className={cx('rounded-xl border px-3 py-2 text-left', mode === value ? 'border-accent bg-accent-soft' : 'border-line hover:bg-surface-2')}
                >
                  <span className="block text-sm font-semibold">{title}</span>
                  <span className="block text-xs text-muted">{hint}</span>
                </button>
              ))}
            </div>
            <Button variant="flame" icon={<Flame className="size-4" />} disabled={busy} loading={mutations.write.isPending} onClick={write}>
              {series.error && written > 0
                ? `Resume: write the ${todo.length} remaining`
                : `Write all ${todo.length} unwritten part${todo.length > 1 ? 's' : ''}`}
            </Button>
          </div>
        )
      )}
      {error && <Notice tone="error">{errorText(error)}</Notice>}
    </Card>
  )
}

function PartRow({
  series,
  part,
  live,
  busy,
  onEdit,
  onWritten,
}: {
  series: SeriesOut
  part: SeriesPartOut
  live?: PartProgress
  busy: boolean
  onEdit: () => void
  onWritten: (jobId: string) => void
}) {
  const mutations = useSeriesMutations(series.id)
  const { generate } = useProjectMutations(part.project_id)
  const ids = series.parts.map((p) => p.project_id)
  const state = live && live.status === 'writing' ? 'writing' : part.state
  const info = PART_STATES[state]
  const planning = part.active_job_kind === 'series_next'
  const remove = () => {
    const question =
      part.state === 'written'
        ? `Take "${part.title}" out of the series? The post stays on your Posts page.`
        : `Delete the planned part "${part.title}"? Nothing has been written for it.`
    if (window.confirm(question)) mutations.removePart.mutate(part.project_id)
  }
  const plan = part.plan
  return (
    <li>
      <Card className="flex gap-4" padded>
        <div className="hidden w-28 shrink-0 sm:block">
          {part.thumbnail_url ? (
            <img src={part.thumbnail_url} alt="" className="aspect-[16/9] w-full rounded-lg object-cover" />
          ) : (
            <div className="flex aspect-[16/9] w-full items-center justify-center rounded-lg bg-surface-2 text-2xl font-bold text-muted">{part.position}</div>
          )}
        </div>
        <div className="min-w-0 flex-1 space-y-2">
          <div className="flex flex-wrap items-center gap-2">
            <span className="text-xs font-semibold tracking-wide text-muted uppercase">{partLabel(part)}</span>
            <Badge tone={info.tone}>{planning ? 'Planning…' : info.label}</Badge>
            {plan.subject && <Badge>{plan.subject}</Badge>}
          </div>
          <Link to={`/projects/${part.project_id}`} className="block text-lg leading-snug font-bold hover:underline">
            {part.title || 'Untitled part'}
          </Link>
          {live && live.status === 'writing' && <ProgressBar value={live.progress} label={live.message || 'Writing'} />}
          {part.state === 'written' && part.covered ? (
            <p className="text-sm text-muted">
              <span className="font-semibold text-fg">What it covered:</span> {part.covered}
            </p>
          ) : (
            plan.brief && <p className="text-sm text-muted">{plan.brief}</p>
          )}
          {!!plan.covers?.length && (
            <ul className="flex flex-wrap gap-1.5" aria-label="Covers">
              {plan.covers?.map((c) => (
                <li key={c} className="rounded-full bg-accent-soft px-2.5 py-0.5 text-xs">
                  {c}
                </li>
              ))}
            </ul>
          )}
          {!!plan.avoids?.length && <p className="text-xs text-muted">Leaves to other parts: {plan.avoids.join('; ')}</p>}
          {part.state === 'error' && part.error && <Notice tone="error">{part.error}</Notice>}
          <div className="flex flex-wrap gap-2 pt-1">
            {part.state !== 'written' && part.state !== 'writing' && (
              <Button
                size="sm"
                variant="secondary"
                icon={<Flame className="size-4" />}
                disabled={busy || planning}
                loading={generate.isPending}
                onClick={() => generate.mutate(undefined, { onSuccess: (job) => onWritten(job.id) })}
              >
                Write this part
              </Button>
            )}
            <Button size="sm" variant="ghost" icon={<Pencil className="size-4" />} disabled={planning} onClick={onEdit}>
              Edit plan
            </Button>
            <Button
              size="sm"
              variant="ghost"
              icon={<ArrowUp className="size-4" />}
              aria-label={`Move ${part.title} up`}
              disabled={part.position === 1 || mutations.reorder.isPending}
              onClick={() => mutations.reorder.mutate(moved(ids, part.project_id, -1))}
            />
            <Button
              size="sm"
              variant="ghost"
              icon={<ArrowDown className="size-4" />}
              aria-label={`Move ${part.title} down`}
              disabled={part.position === ids.length || mutations.reorder.isPending}
              onClick={() => mutations.reorder.mutate(moved(ids, part.project_id, 1))}
            />
            <Button
              size="sm"
              variant="ghost"
              icon={<Trash2 className="size-4" />}
              aria-label={part.state === 'written' ? `Take ${part.title} out of the series` : `Delete ${part.title}`}
              disabled={state === 'writing' || planning}
              onClick={remove}
            />
          </div>
          {generate.error && <Notice tone="error">{errorText(generate.error)}</Notice>}
        </div>
      </Card>
    </li>
  )
}
