import { Layers, PenLine, Plus } from 'lucide-react'
import { Link } from 'react-router'

import { useSeriesKinds, useSeriesList } from '../../api/hooks'
import { Badge, Button, Card, EmptyState, PageHeader, Spinner } from '../../components/ui'
import { FALLBACK_KINDS } from '../../lib/series'

export function SeriesListPage() {
  const { data: series, isLoading } = useSeriesList()
  const { data: kinds = FALLBACK_KINDS } = useSeriesKinds()
  const kindLabel = (id: string) => kinds.find((k) => k.id === id)?.label ?? id
  const newSeries = (
    <Link to="/series/new">
      <Button variant="flame" icon={<Plus className="size-4" />}>
        New series
      </Button>
    </Link>
  )
  return (
    <>
      <PageHeader
        title="Series"
        subtitle="Posts that belong together: a course that gets more advanced, a recurring recipe, or chapters of a mini book."
        actions={newSeries}
      />
      {isLoading ? (
        <Spinner />
      ) : !series?.length ? (
        <EmptyState icon={<Layers className="size-8" />} title="No series yet" action={newSeries}>
          <p>Three ways to start one:</p>
          <ul className="mt-2 space-y-1 text-left">
            <li>
              <strong>Plan a whole series</strong> from one brief (up to 10 parts), review the outline, then write every part.
            </li>
            <li>
              <strong>Write the next post</strong> after any post you have: open it and choose <em>Start a series from this post</em> under Series.
            </li>
            <li>
              <strong>Group posts</strong> you already wrote:{' '}
              <Link to="/?select=1" className="font-semibold text-accent hover:underline">
                select them on the Posts page
              </Link>
              .
            </li>
          </ul>
        </EmptyState>
      ) : (
        <div className="grid gap-5 sm:grid-cols-2 xl:grid-cols-3">
          {series.map((s) => (
            <Card key={s.id} padded={false} className="flex flex-col overflow-hidden">
              <Link to={`/series/${s.id}`} className="grid aspect-[16/9] grid-cols-2 grid-rows-2 gap-px bg-line" aria-hidden tabIndex={-1}>
                {Array.from({ length: 4 }, (_, i) =>
                  s.thumbnails[i] ? (
                    <img key={i} src={s.thumbnails[i]} alt="" className="size-full object-cover" />
                  ) : (
                    <span key={i} className="flex items-center justify-center bg-surface-2 text-muted">
                      {i === 0 && <PenLine className="size-6" />}
                    </span>
                  ),
                )}
              </Link>
              <div className="flex flex-1 flex-col gap-2 p-4">
                <div className="flex flex-wrap gap-1.5">
                  <Badge tone="accent">{kindLabel(s.kind)}</Badge>
                  <Badge tone={s.written === s.planned && s.planned > 0 ? 'success' : 'neutral'}>
                    {s.written} of {s.planned} written
                  </Badge>
                  {s.status !== 'idle' && <Badge tone="flame">{s.status === 'planning' ? 'Planning…' : 'Writing…'}</Badge>}
                </div>
                <Link to={`/series/${s.id}`} className="text-lg leading-snug font-bold hover:underline">
                  {s.title || 'Untitled series'}
                </Link>
                {s.description && <p className="line-clamp-3 text-sm text-muted">{s.description}</p>}
                <p className="mt-auto text-xs text-muted">as {s.persona_name}</p>
              </div>
            </Card>
          ))}
        </div>
      )}
    </>
  )
}
