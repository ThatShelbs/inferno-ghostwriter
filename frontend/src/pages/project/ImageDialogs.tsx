import { Layers, Trash2, Wand2 } from 'lucide-react'
import { useState } from 'react'

import { errorText } from '../../api/client'
import type { Maker, useImageMutations } from '../../api/hooks'
import type { ImageOut } from '../../api/types.gen'
import { Badge, Button, Dialog, Field, Input, Notice, Select, Textarea } from '../../components/ui'
import { cx } from '../../lib/cx'
import { currentVersion, dataBadge, kindLabel, looksLikeNewWords } from '../../lib/imageRoom'
import { ImageModelPicker } from './ImageModelPicker'
import { FreeformSwitch } from './ImageRules'

type Mutations = ReturnType<typeof useImageMutations>

const PROVIDER_LABEL: Record<string, string> = {
  'claude-svg': 'Claude SVG',
  'vega-lite': 'Claude + Vega-Lite',
  'claude-meme': 'Claude meme',
  'claude-opening': 'Claude + layout',
  'claude-scene': 'Claude scene',
  'claude-art': 'Claude generative art',
  'claude-diagram': 'Claude diagram',
  'claude-slide': 'Claude slide',
  'gpt-image': 'GPT image (ChatGPT)',
  'hands-on-code': 'Real-data chart (code run on this computer)',
  montage: 'Side-by-side sheet',
  placeholder: 'Placeholder',
  upload: 'Your upload',
}

/** Tell Claude what to change ("make the arrows orange"); the rest of the image stays. */
export function EditDialog({
  image,
  mutations,
  onClose,
  onJob,
  online = [],
  onWords,
}: {
  image: ImageOut
  mutations: Mutations
  onClose: () => void
  onJob: (id: string) => void
  /** `useImageModels()`: the optional models signed in now. */
  online?: readonly string[]
  /** Opens Words, for an image whose words can be set exactly (a meme or a code-drawn opener). */
  onWords?: () => void
}) {
  const [instruction, setInstruction] = useState('')
  const [model, setModel] = useState<Maker>('auto')
  const [freeform, setFreeform] = useState(!!image.freeform)
  // Only GPT can change a painting, so a painting's edit offers no choice.
  const painted = image.provider === 'gpt-image'
  // A hands-on picture is the output of the code above it, so editing it edits that code (and the post) and runs it again.
  const code = image.kind === 'hands_on_viz'
  return (
    <Dialog open onClose={onClose} title={code ? 'Edit the code' : 'Edit: change only this'}>
      <form
        className="space-y-4"
        onSubmit={(e) => {
          e.preventDefault()
          mutations.edit.mutate(
            { id: image.id, instruction: instruction.trim(), model, freeform: freeform !== !!image.freeform ? freeform : undefined },
            {
              onSuccess: (j) => {
                onJob(j.id)
                onClose()
              },
            },
          )
        }}
      >
        <Field
          label="What should change?"
          hint={
            code
              ? 'Claude changes the code in your post as you describe, runs it again and keeps the new chart. The current picture stays in Versions and the old code in the post history.'
              : image.provider === 'upload'
                ? 'Change only this: your picture is recreated with this change (same content, words and layout). From then on it edits, redraws and builds on like any image. The original stays in Versions.'
                : 'Change only this: the picture on show is changed (earlier edits stay) and the rest is kept. To try the idea again instead, use Redraw. The current version stays in Versions.'
          }
          htmlFor={`instruct-${image.id}`}
        >
          <Textarea
            id={`instruct-${image.id}`}
            rows={3}
            maxLength={2000}
            value={instruction}
            autoFocus
            placeholder={code ? 'Sort the bars by total and label the axes in percent' : 'Make the arrows orange and label the y-axis in percent'}
            onChange={(e) => setInstruction(e.target.value)}
          />
        </Field>
        {onWords && !code && looksLikeNewWords(instruction) && (
          <Notice tone="info">
            <span>
              Only changing the words? <strong>Words</strong> sets them exactly as you type them
              {painted ? ' (ChatGPT repaints the picture with them).' : ', with no redraw and no model call.'}
            </span>{' '}
            <Button size="sm" variant="secondary" type="button" onClick={onWords}>
              Open Words
            </Button>
          </Notice>
        )}
        {!code && <FreeformSwitch checked={freeform} onChange={setFreeform} />}
        {painted && !code && <p className="text-xs text-muted">ChatGPT painted this picture, so ChatGPT changes it (it sees the picture on show).</p>}
        {!painted && !code && <ImageModelPicker id={`edit-model-${image.id}`} value={model} onChange={setModel} online={online} image={image} />}
        {mutations.edit.error && <Notice tone="error">{errorText(mutations.edit.error)}</Notice>}
        <Button type="submit" icon={<Wand2 className="size-4" />} loading={mutations.edit.isPending} disabled={instruction.trim().length < 3}>
          {code ? 'Edit code' : 'Edit image'}
        </Button>
      </form>
    </Dialog>
  )
}

/** Caption, credit and alt text. */
export function CaptionDialog({ image, mutations, onClose }: { image: ImageOut; mutations: Mutations; onClose: () => void }) {
  const [caption, setCaption] = useState(image.caption)
  const [alt, setAlt] = useState(image.alt)
  const [credit, setCredit] = useState(image.credit)
  return (
    <Dialog open onClose={onClose} title="Caption & alt text">
      <form
        className="space-y-4"
        onSubmit={(e) => {
          e.preventDefault()
          mutations.update.mutate({ id: image.id, caption, alt, credit }, { onSuccess: onClose })
        }}
      >
        <Field label="Caption" htmlFor={`cap-${image.id}`}>
          <Input id={`cap-${image.id}`} value={caption} onChange={(e) => setCaption(e.target.value)} />
        </Field>
        <Field label="Credit" hint="Who made it and with what model or tool." htmlFor={`credit-${image.id}`}>
          <Input id={`credit-${image.id}`} value={credit} onChange={(e) => setCredit(e.target.value)} />
        </Field>
        <Field label="Alt text" hint="Describes the image for screen readers. The judge writes it from what the picture shows." htmlFor={`alt-${image.id}`}>
          <Input id={`alt-${image.id}`} value={alt} onChange={(e) => setAlt(e.target.value)} />
        </Field>
        {!alt.trim() && (
          <Notice tone="warn">No alt text: readers using a screen reader will not know what this picture shows, and exports use its purpose instead.</Notice>
        )}
        <Button type="submit" loading={mutations.update.isPending}>
          Save
        </Button>
      </form>
    </Dialog>
  )
}

/**
 * Every picture this image has had, newest first, each saying how it was made ("Edit: bolder arrows · ChatGPT"):
 * redraws, edits, picked ideas, uploads, the runners-up of each run and the versions drawn for earlier drafts of the
 * post. Clicking one brings it back through the card, so the card offers Undo afterwards (the same restore path as
 * the ideas board's "Bring it back" and the finalists).
 */
export function VersionsDialog({
  image,
  pending,
  onRestore,
  onClose,
}: {
  image: ImageOut
  pending?: boolean
  onRestore: (index: number) => void
  onClose: () => void
}) {
  const shown = currentVersion(image)
  const [filter, setFilter] = useState<'all' | 'kept'>('all')
  const entries = [...image.history].reverse().filter((e) => filter === 'all' || e.current || !e.runner_up)
  const runnersUp = image.history.filter((e) => e.runner_up).length
  return (
    <Dialog open onClose={onClose} title={`Image versions (${image.history.length})`} wide>
      <p className="mb-3 text-sm text-muted">
        Every picture this image has had, newest first: redraws, edits, picked ideas, the runners-up of each run and pictures from earlier drafts of the post.
        Click one to put it back on show. Nothing is redrawn and nothing is lost; Undo on the card goes back.
      </p>
      {runnersUp > 0 && (
        <div className="mb-3 flex gap-1.5 text-xs" role="group" aria-label="Which versions">
          {(['all', 'kept'] as const).map((f) => (
            <button
              key={f}
              type="button"
              aria-pressed={filter === f}
              onClick={() => setFilter(f)}
              className={cx('rounded-full border px-2.5 py-0.5', filter === f ? 'border-accent bg-accent-soft font-semibold' : 'border-line')}
            >
              {f === 'all' ? `All (${image.history.length})` : `Shown on the post only (${image.history.length - runnersUp})`}
            </button>
          ))}
        </div>
      )}
      <div className="grid gap-4 sm:grid-cols-2">
        {entries.map((entry) => {
          const current = entry.index === shown
          return (
            <button
              key={entry.index}
              type="button"
              disabled={pending || current}
              aria-current={current || undefined}
              className={cx(
                'rounded-xl border-2 p-2 text-left disabled:cursor-default',
                current ? 'border-accent' : 'border-line hover:border-accent disabled:opacity-60',
              )}
              onClick={() => onRestore(entry.index)}
            >
              <img src={entry.url} alt={`Version ${entry.index + 1}`} className="w-full rounded-lg" />
              <p className="mt-1 text-sm font-medium">{entry.how || (entry.index === 0 ? 'First draft' : `Version ${entry.index + 1}`)}</p>
              <p className="mt-0.5 flex flex-wrap items-center gap-1.5 text-xs text-muted">
                {current && <Badge tone="accent">On show</Badge>}
                {entry.runner_up && <Badge>Runner-up</Badge>}
                {entry.earlier_draft && <Badge>Earlier draft</Badge>}v{entry.index + 1} · {PROVIDER_LABEL[entry.provider] ?? entry.provider}
                {dataBadge(entry) ? ` · ${dataBadge(entry)?.label}` : ''} {entry.created_at ? `· ${new Date(entry.created_at).toLocaleString()}` : ''}
              </p>
            </button>
          )
        })}
      </div>
    </Dialog>
  )
}

/** Take an in-body image out of the post. The text history keeps the post from before, so it can be brought back. */
export function RemoveDialog({ image, mutations, onClose }: { image: ImageOut; mutations: Mutations; onClose: () => void }) {
  return (
    <Dialog open onClose={onClose} title="Remove this image?">
      <div className="space-y-4">
        <p className="text-sm">
          The {kindLabel(image).toLowerCase()} and its spot in the post are taken out; the paragraphs around it close up. Changed your mind? Restore
          &ldquo;Before removing an image&rdquo; from the post&rsquo;s text history and it comes back with every version.
        </p>
        {mutations.remove.error && <Notice tone="error">{errorText(mutations.remove.error)}</Notice>}
        <div className="flex flex-wrap gap-2">
          <Button
            variant="danger"
            icon={<Trash2 className="size-4" />}
            loading={mutations.remove.isPending}
            onClick={() => mutations.remove.mutate(image.id, { onSuccess: onClose })}
          >
            Remove image
          </Button>
          <Button variant="secondary" onClick={onClose}>
            Keep it
          </Button>
        </div>
      </div>
    </Dialog>
  )
}

/** Draw this image from an earlier one, so both share the same data, colors and shapes. */
export function BuildOnDialog({
  image,
  bases,
  labelOf,
  mutations,
  onClose,
  onJob,
}: {
  image: ImageOut
  bases: ImageOut[]
  labelOf: (other: ImageOut) => string
  mutations: Mutations
  onClose: () => void
  onJob: (id: string) => void
}) {
  const [choice, setChoice] = useState(image.builds_on ?? '')
  const pending = mutations.buildOn.isPending || mutations.clearBuildOn.isPending
  const error = mutations.buildOn.error ?? mutations.clearBuildOn.error
  return (
    <Dialog open onClose={onClose} title="Build on an earlier image">
      <form
        className="space-y-4"
        onSubmit={(e) => {
          e.preventDefault()
          if (!choice) return mutations.clearBuildOn.mutate(image.id, { onSuccess: onClose })
          mutations.buildOn.mutate(
            { id: image.id, slotId: choice },
            {
              onSuccess: (j) => {
                onJob(j.id)
                onClose()
              },
            },
          )
        }}
      >
        <p className="text-sm text-muted">
          When two images tell one story (a chart, then the same chart split into groups), draw the second from the first: it reuses the same data, colors and
          shapes and adds only what is new. Your own pictures can be built on too.
        </p>
        <Field label="This image builds on" htmlFor={`builds-on-${image.id}`}>
          <Select id={`builds-on-${image.id}`} value={choice} disabled={pending} onChange={(e) => setChoice(e.target.value)}>
            <option value="">Nothing (it stands alone)</option>
            {bases.map((other) => (
              <option key={other.id} value={other.slot_id}>
                {labelOf(other)}
              </option>
            ))}
          </Select>
        </Field>
        <p className="text-xs text-muted">
          {choice ? 'This image is drawn again from the one you chose. The current version stays in Versions.' : 'The image keeps its current picture.'}
        </p>
        {error && <Notice tone="error">{errorText(error)}</Notice>}
        <Button type="submit" icon={<Layers className="size-4" />} loading={pending} disabled={choice === (image.builds_on ?? '')}>
          {choice ? 'Draw it from that image' : 'Stand alone'}
        </Button>
      </form>
    </Dialog>
  )
}
