import { FolderGit2, Paintbrush, RefreshCw, Trash2 } from 'lucide-react'
import { useState } from 'react'

import { errorText } from '../../api/client'
import { useRescanSeriesRepo, useSeriesMutations } from '../../api/hooks'
import type { SeriesOut, SeriesTemplate } from '../../api/types.gen'
import { SchemeFields } from '../../components/BrandKitFields'
import { Button, Card, Notice, Switch, Textarea } from '../../components/ui'
import { FALLBACK_STYLES, notebookName } from '../../lib/repos'
import { toList } from '../../lib/series'

/** "Heading: role" lines back to template sections. */
function sectionsFrom(text: string): SeriesTemplate['sections'] {
  return toList(text)
    .slice(0, 12)
    .map((line) => {
      const [heading, ...role] = line.split(':')
      return { heading: heading.trim(), role: role.join(':').trim() }
    })
    .filter((s) => s.heading)
}

const sectionsText = (template: SeriesTemplate) => (template.sections ?? []).map((s) => (s.role ? `${s.heading}: ${s.role}` : s.heading)).join('\n')

/** The bible, the shared look, the recurring template and deleting the series. */
export function SeriesSideCards({ series, busy, onDeleted }: { series: SeriesOut; busy: boolean; onDeleted: () => void }) {
  const { update, applyLook, remove } = useSeriesMutations(series.id)
  const [sections, setSections] = useState(() => sectionsText(series.template))
  const bible = series.bible as {
    journey?: string
    shared_terms?: { term: string; meaning: string }[]
    running_jokes?: { joke: string; introduce_in: number; callbacks_in?: number[] }[]
    conventions?: string[]
  }
  const look = series.look
  const template = series.template
  const setLook = (patch: Partial<SeriesOut['look']>) => update.mutate({ look: { ...look, ...patch } })
  const written = series.parts.filter((p) => p.state === 'written').length
  return (
    <div className="space-y-5">
      {series.repo && <RepoCard series={series} busy={busy} />}
      {bible.journey && (
        <Card className="space-y-3">
          <h2 className="font-bold">Series bible</h2>
          <p className="text-sm">{bible.journey}</p>
          {!!bible.shared_terms?.length && (
            <div>
              <p className="text-xs font-semibold tracking-wide text-muted uppercase">Shared terms</p>
              <ul className="mt-1 space-y-1 text-sm">
                {bible.shared_terms.map((t) => (
                  <li key={t.term}>
                    <strong>{t.term}</strong>: {t.meaning}
                  </li>
                ))}
              </ul>
            </div>
          )}
          {!!bible.running_jokes?.length && (
            <div>
              <p className="text-xs font-semibold tracking-wide text-muted uppercase">Running jokes</p>
              <ul className="mt-1 space-y-1 text-sm">
                {bible.running_jokes.map((j) => (
                  <li key={j.joke}>
                    {j.joke}{' '}
                    <span className="text-muted">
                      (part {j.introduce_in}
                      {j.callbacks_in?.length ? `, back in ${j.callbacks_in.join(', ')}` : ''})
                    </span>
                  </li>
                ))}
              </ul>
            </div>
          )}
          {!!bible.conventions?.length && (
            <div>
              <p className="text-xs font-semibold tracking-wide text-muted uppercase">Every part</p>
              <ul className="mt-1 list-disc space-y-1 pl-5 text-sm">
                {bible.conventions.map((c) => (
                  <li key={c}>{c}</li>
                ))}
              </ul>
            </div>
          )}
        </Card>
      )}
      <Card className="space-y-3">
        <div className="flex items-center justify-between gap-3">
          <div>
            <h2 className="font-bold">Matching look</h2>
            <p className="text-sm text-muted">One color scheme for every part&rsquo;s images.</p>
          </div>
          <Switch checked={look.enabled ?? true} label="Matching look" disabled={update.isPending} onChange={(enabled) => setLook({ enabled })} />
        </div>
        {look.enabled && (
          <>
            <SchemeFields ramp={look.ramp ?? ''} surface={look.surface ?? ''} idPrefix="look-" onChange={(patch) => setLook(patch)} />
            <p className="text-xs text-muted">
              Parts not written yet take it at once. Written parts take it when you apply it (their images change at the next redraw).
            </p>
            <Button
              size="sm"
              variant="secondary"
              icon={<Paintbrush className="size-4" />}
              disabled={!written}
              loading={applyLook.isPending}
              onClick={() => applyLook.mutate()}
            >
              Apply to all {series.parts.length} parts
            </Button>
          </>
        )}
      </Card>
      <Card className="space-y-3">
        <div className="flex items-center justify-between gap-3">
          <div>
            <h2 className="font-bold">Recurring template</h2>
            <p className="text-sm text-muted">The same sections, in order, in every part.</p>
          </div>
          <Switch
            checked={template.enabled ?? false}
            label="Recurring template"
            disabled={update.isPending}
            onChange={(enabled) => update.mutate({ template: { ...template, enabled } })}
          />
        </div>
        {template.enabled && (
          <>
            <Textarea
              aria-label="Template sections"
              rows={5}
              value={sections}
              placeholder={'The setup: what we build\nThe build: step by step\nThe verdict: how it compares'}
              onChange={(e) => setSections(e.target.value)}
            />
            <p className="text-xs text-muted">One section per line, &ldquo;Heading: what it does&rdquo;. Empty = learned from the outline or the first part.</p>
            <Button
              size="sm"
              variant="secondary"
              loading={update.isPending}
              disabled={sections === sectionsText(template)}
              onClick={() => update.mutate({ template: { ...template, sections: sectionsFrom(sections) } })}
            >
              Save sections
            </Button>
          </>
        )}
      </Card>
      {update.error && <Notice tone="error">{errorText(update.error)}</Notice>}
      <Card className="space-y-2">
        <h2 className="font-bold">Delete series</h2>
        <p className="text-sm text-muted">Written posts stay on your Posts page; planned parts are deleted.</p>
        <Button
          size="sm"
          variant="danger"
          icon={<Trash2 className="size-4" />}
          disabled={busy}
          loading={remove.isPending}
          onClick={() => window.confirm(`Delete the series "${series.title}"?`) && remove.mutate(undefined, { onSuccess: onDeleted })}
        >
          Delete series
        </Button>
        {remove.error && <Notice tone="error">{errorText(remove.error)}</Notice>}
      </Card>
    </div>
  )
}

/** Where a repo series comes from, and *Rescan*: new notebooks become planned parts (written parts never change). */
function RepoCard({ series, busy }: { series: SeriesOut; busy: boolean }) {
  const rescan = useRescanSeriesRepo(series.id)
  const repo = series.repo
  if (!repo) return null
  const style = FALLBACK_STYLES.find((s) => s.id === repo.style)
  const scanned = repo.scanned_at ? new Date(repo.scanned_at).toLocaleDateString() : ''
  const added = rescan.data?.added ?? []
  const missing = rescan.data?.missing ?? []
  return (
    <Card className="space-y-3">
      <h2 className="flex items-center gap-2 font-bold">
        <FolderGit2 className="size-4 text-accent" aria-hidden />
        From a repo
      </h2>
      <p className="text-sm">
        {repo.ref.startsWith('https://') ? (
          <a className="font-semibold underline" href={repo.ref} target="_blank" rel="noreferrer">
            {repo.label}
          </a>
        ) : (
          <span className="font-semibold" title={repo.ref}>
            {repo.label}
          </span>
        )}
        {style && <span className="text-muted"> · {style.label}</span>}
      </p>
      {repo.style === 'course_repo' && (
        <p className="text-xs text-muted">
          {repo.part0 ? 'Part 0 introduces the course, then ' : ''}one part per notebook{scanned && `; last read ${scanned}`}.
        </p>
      )}
      <Button size="sm" variant="secondary" icon={<RefreshCw className="size-4" />} disabled={busy} loading={rescan.isPending} onClick={() => rescan.mutate()}>
        Rescan the repo
      </Button>
      {rescan.data && (
        <p className="text-sm" role="status">
          {added.length ? `Added ${added.length} planned part${added.length === 1 ? '' : 's'}: ${added.map(notebookName).join(', ')}.` : 'No new notebooks.'}
          {missing.length > 0 && ` Gone from the repo: ${missing.map(notebookName).join(', ')}.`}
        </p>
      )}
      {rescan.error && <Notice tone="error">{errorText(rescan.error)}</Notice>}
    </Card>
  )
}
