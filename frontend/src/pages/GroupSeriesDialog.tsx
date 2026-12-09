import { useState } from 'react'
import { useNavigate } from 'react-router'

import { errorText } from '../api/client'
import { useSeriesKinds, useSeriesMutations } from '../api/hooks'
import { Button, Dialog, Field, Input, Notice } from '../components/ui'
import { cx } from '../lib/cx'
import { FALLBACK_KINDS, type SeriesKind } from '../lib/series'

/** Name the series the chosen posts become (in the order they were picked). */
export function GroupSeriesDialog({ projectIds, titles, onClose }: { projectIds: number[]; titles: string[]; onClose: () => void }) {
  const navigate = useNavigate()
  const { create } = useSeriesMutations()
  const { data: kinds = FALLBACK_KINDS } = useSeriesKinds()
  const [title, setTitle] = useState('')
  const [kind, setKind] = useState<SeriesKind>('progression')
  return (
    <Dialog open onClose={onClose} title={`Group ${projectIds.length} posts into a series`} wide>
      <form
        className="space-y-4"
        onSubmit={(e) => {
          e.preventDefault()
          create.mutate({ project_ids: projectIds, title, kind, plan: false }, { onSuccess: (data) => navigate(`/series/${data.series.id}`) })
        }}
      >
        <ol className="list-decimal space-y-1 pl-5 text-sm">
          {titles.map((t, i) => (
            <li key={projectIds[i]}>{t}</li>
          ))}
        </ol>
        <p className="text-xs text-muted">In the order you picked them; reorder on the series page.</p>
        <Field label="Series title" hint="Empty = named after the first post." htmlFor="group-title">
          <Input id="group-title" value={title} maxLength={200} onChange={(e) => setTitle(e.target.value)} />
        </Field>
        <fieldset className="space-y-2">
          <legend className="mb-1 text-sm font-semibold">What kind of series?</legend>
          <div className="grid gap-2">
            {kinds.map((k) => (
              <label
                key={k.id}
                className={cx(
                  'cursor-pointer rounded-lg border p-3 text-sm',
                  kind === k.id ? 'border-accent bg-accent-soft' : 'border-line hover:bg-surface-2',
                )}
              >
                <input type="radio" name="group-kind" value={k.id} checked={kind === k.id} onChange={() => setKind(k.id)} className="sr-only" />
                <span className="block font-semibold">{k.label}</span>
                <span className="block text-xs text-muted">{k.hint}</span>
              </label>
            ))}
          </div>
        </fieldset>
        {create.error && <Notice tone="error">{errorText(create.error)}</Notice>}
        <div className="flex justify-end gap-2">
          <Button variant="ghost" onClick={onClose}>
            Cancel
          </Button>
          <Button type="submit" loading={create.isPending}>
            Group into a series
          </Button>
        </div>
      </form>
    </Dialog>
  )
}
