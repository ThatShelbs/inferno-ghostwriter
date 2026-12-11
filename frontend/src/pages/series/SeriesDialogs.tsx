import { useState } from 'react'

import { errorText } from '../../api/client'
import { useSeriesKinds, useSeriesMutations } from '../../api/hooks'
import type { SeriesOut, SeriesPartOut, SeriesPartPlan } from '../../api/types.gen'
import { Button, Dialog, Field, Input, Notice, Select, Textarea } from '../../components/ui'
import { FALLBACK_KINDS, MAX_PARTS, MIN_PARTS, toList, type SeriesKind } from '../../lib/series'

const LISTS: [keyof SeriesPartPlan, string, string][] = [
  ['covers', 'Covers', 'What only this part covers, one per line.'],
  ['avoids', 'Leaves to other parts', 'Topics this part must leave alone, naming the part, e.g. "Color scales (part 3)".'],
  ['callbacks', 'Brings back on purpose', 'Jokes, examples or ideas from earlier parts this one revisits.'],
  ['setups', 'Sets up for later', 'What this part plants for a later part.'],
  ['examples', 'Examples reserved for it', 'Datasets, stories or examples no other part uses.'],
]

/** Edit what the outline asks of one part (an unwritten part's brief follows). */
export function PartEditDialog({
  part,
  onClose,
  onSave,
  saving,
  error,
}: {
  part: SeriesPartOut
  onClose: () => void
  onSave: (plan: SeriesPartPlan) => void
  saving: boolean
  error: unknown
}) {
  const [plan, setPlan] = useState<SeriesPartPlan>({ ...part.plan, title: part.plan.title || part.title })
  const [lists, setLists] = useState<Record<string, string>>(() =>
    Object.fromEntries(LISTS.map(([key]) => [key, ((part.plan[key] as string[] | undefined) ?? []).join('\n')])),
  )
  const save = () => onSave({ ...plan, ...Object.fromEntries(LISTS.map(([key]) => [key, toList(lists[key] ?? '').slice(0, 8)])) })
  return (
    <Dialog open onClose={onClose} title={`Part ${part.position}: the plan`} wide>
      <form
        className="space-y-4"
        onSubmit={(e) => {
          e.preventDefault()
          save()
        }}
      >
        {part.state === 'written' && <Notice>This part is written: the plan guides the parts after it. Edit the post itself to change its text.</Notice>}
        <Field label="Title" htmlFor="part-title">
          <Input id="part-title" value={plan.title} maxLength={200} onChange={(e) => setPlan({ ...plan, title: e.target.value })} />
        </Field>
        <div className="grid gap-4 sm:grid-cols-2">
          <Field label="Level" hint="101, 102, 201 in a progression." htmlFor="part-level">
            <Input id="part-level" value={plan.level} maxLength={12} onChange={(e) => setPlan({ ...plan, level: e.target.value })} />
          </Field>
          <Field label="Subject" hint="This part's package, tool or case in a recurring series." htmlFor="part-subject">
            <Input id="part-subject" value={plan.subject} maxLength={80} onChange={(e) => setPlan({ ...plan, subject: e.target.value })} />
          </Field>
        </div>
        <Field label="Brief" htmlFor="part-brief">
          <Textarea id="part-brief" rows={4} value={plan.brief} maxLength={4000} onChange={(e) => setPlan({ ...plan, brief: e.target.value })} />
        </Field>
        <div className="grid gap-4 sm:grid-cols-2">
          {LISTS.map(([key, label, hint]) => (
            <Field key={key} label={label} hint={hint} htmlFor={`part-${key}`}>
              <Textarea id={`part-${key}`} rows={3} value={lists[key]} onChange={(e) => setLists({ ...lists, [key]: e.target.value })} />
            </Field>
          ))}
        </div>
        {error ? <Notice tone="error">{errorText(error)}</Notice> : null}
        <div className="flex justify-end gap-2">
          <Button variant="ghost" onClick={onClose}>
            Cancel
          </Button>
          <Button type="submit" loading={saving} disabled={!plan.title?.trim()}>
            Save the plan
          </Button>
        </div>
      </form>
    </Dialog>
  )
}

/** Title, arc, kind and size of the series. */
export function SeriesEditDialog({ series, onClose }: { series: SeriesOut; onClose: () => void }) {
  const { update } = useSeriesMutations(series.id)
  const { data: kinds = FALLBACK_KINDS } = useSeriesKinds()
  const [title, setTitle] = useState(series.title)
  const [description, setDescription] = useState(series.description)
  const [brief, setBrief] = useState(series.brief)
  const [kind, setKind] = useState<SeriesKind>(series.kind)
  const [count, setCount] = useState(series.part_count)
  const floor = Math.max(MIN_PARTS, series.parts.length)
  return (
    <Dialog open onClose={onClose} title="Edit series" wide>
      <form
        className="space-y-4"
        onSubmit={(e) => {
          e.preventDefault()
          update.mutate({ title, description, brief, kind, part_count: count }, { onSuccess: onClose })
        }}
      >
        <Field label="Title" htmlFor="series-title">
          <Input id="series-title" value={title} maxLength={200} onChange={(e) => setTitle(e.target.value)} />
        </Field>
        <Field label="The arc" hint="Where the series takes the reader, part by part." htmlFor="series-description">
          <Textarea id="series-description" rows={3} value={description} onChange={(e) => setDescription(e.target.value)} />
        </Field>
        <Field label="Brief" hint="What you asked for: planning the outline again starts from it." htmlFor="series-edit-brief">
          <Textarea id="series-edit-brief" rows={4} value={brief} onChange={(e) => setBrief(e.target.value)} />
        </Field>
        <div className="grid gap-4 sm:grid-cols-2">
          <Field label="Kind" htmlFor="series-kind">
            <Select id="series-kind" value={kind} onChange={(e) => setKind(e.target.value as SeriesKind)}>
              {kinds.map((k) => (
                <option key={k.id} value={k.id}>
                  {k.label}
                </option>
              ))}
            </Select>
          </Field>
          <Field label="Number of parts" hint={`Planning fills the series up to this many (${floor}-${MAX_PARTS}).`} htmlFor="series-count">
            <Input
              id="series-count"
              type="number"
              min={floor}
              max={MAX_PARTS}
              value={count}
              onChange={(e) => setCount(Math.min(MAX_PARTS, Math.max(floor, Number(e.target.value) || floor)))}
            />
          </Field>
        </div>
        {update.error && <Notice tone="error">{errorText(update.error)}</Notice>}
        <div className="flex justify-end gap-2">
          <Button variant="ghost" onClick={onClose}>
            Cancel
          </Button>
          <Button type="submit" loading={update.isPending} disabled={!title.trim()}>
            Save
          </Button>
        </div>
      </form>
    </Dialog>
  )
}
