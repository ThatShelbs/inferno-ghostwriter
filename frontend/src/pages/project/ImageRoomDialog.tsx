import { Check, ChevronDown, Lightbulb, PencilLine, RefreshCw, SkipForward, Sparkles, X } from 'lucide-react'
import { type ReactNode, useState } from 'react'

import type { Maker } from '../../api/hooks'
import type { ImageFormatOut, ImageRoomOut, PitchOut } from '../../api/types.gen'
import { Badge, Button, Dialog, Field, Input, Spinner, Textarea } from '../../components/ui'
import { cx } from '../../lib/cx'
import {
  boardSections,
  emptyAsk,
  formatGroups,
  pickCost,
  roundCost,
  roundRequest,
  roundSummary,
  scoreLabel,
  STEER_CHIPS,
  type RoundAsk,
} from '../../lib/imageRoom'
import { ImageModelPicker } from './ImageModelPicker'

const ROOM_TITLE: Record<string, string> = {
  opening: 'Opening image ideas',
  meme: 'Meme ideas',
  body: 'Image ideas',
}

/** The author's changes to an idea before it is drawn. */
export interface PitchEdit {
  hook?: string
  concept?: string
  words?: string[]
}

/**
 * The ideas board every image shares (opening image, meme, in-body images). It does two separate things, one per half:
 *
 * 1. **Pick an idea** (top): every idea pitched so far, the one on show first. *Draw this idea* draws exactly that
 *    one (Adjust changes it first); a picture already drawn comes back for free.
 * 2. **Ask for new ideas** (bottom): tick everything the room should consider (ideas to riff on, directions, formats,
 *    your own words) and pitch one new round. It joins the board and its best idea is drawn.
 *
 * Nothing on the board starts a job except the buttons that say "Draw" or "Pitch".
 */
export function ImageRoomDialog({
  open,
  onClose,
  room,
  formats,
  onPick,
  onNext,
  onPitch,
  onFormat,
  onRestore,
  online = [],
  paintBlocked = '',
  busy = false,
  busyLabel = '',
}: {
  open: boolean
  onClose: () => void
  room: ImageRoomOut
  formats: ImageFormatOut[]
  /** Draw this idea as it is (with the author's changes, if any). Each action also says who makes it. */
  onPick: (pitch: PitchOut, maker: Maker, edit?: PitchEdit) => void
  /** Draw the best idea not drawn yet (no new pitching). */
  onNext: (maker: Maker) => void
  /** Pitch a new round with the author's steer ('' for none). */
  onPitch: (note: string, maker: Maker) => void
  /** Pitch a new round in this one format. */
  onFormat: (id: string, note: string, maker: Maker) => void
  /** Bring back the version that drew this idea (no model call). */
  onRestore?: (version: number) => void
  /** `useImageModels()`: the optional models signed in now. */
  online?: readonly string[]
  /** Why ChatGPT may not paint any idea for this image ("Charts are drawn by code..."); '' = it may. */
  paintBlocked?: string
  /** A job for this image is running: the board stays open, shows it, and fills in when the new ideas land. */
  busy?: boolean
  busyLabel?: string
}) {
  const [ask, setAsk] = useState<RoundAsk>(emptyAsk)
  const [maker, setMaker] = useState<Maker>('auto')
  const [showRuledOut, setShowRuledOut] = useState(false)
  const pitches = room.pitches ?? []
  const { current, fresh, tried, ruledOut } = boardSections(pitches)
  const groups = formatGroups(formats, room.suggested ?? [], room.format)
  const newest = Math.max(0, ...pitches.map((p) => p.batch ?? 0))
  const seeded = (pitch: PitchOut) => ask.seeds.some((s) => s.hook === pitch.hook)
  const toggleSeed = (pitch: PitchOut) =>
    setAsk({ ...ask, seeds: seeded(pitch) ? ask.seeds.filter((s) => s.hook !== pitch.hook) : [...ask.seeds, { hook: pitch.hook, concept: pitch.concept }] })
  const toggleSteer = (steer: string) => setAsk({ ...ask, steers: ask.steers.includes(steer) ? ask.steers.filter((s) => s !== steer) : [...ask.steers, steer] })
  const toggleFormat = (f: ImageFormatOut) =>
    setAsk({ ...ask, formats: ask.formats.some((x) => x.id === f.id) ? ask.formats.filter((x) => x.id !== f.id) : [...ask.formats, f] })
  const pitch = () => {
    const { note, format } = roundRequest(ask)
    if (format) onFormat(format, note, maker)
    else onPitch(note, maker)
    setAsk(emptyAsk())
  }
  const card = (p: PitchOut) => (
    <PitchCard
      key={p.index}
      pitch={p}
      isNew={newest > 0 && (p.batch ?? 0) === newest && !p.tried}
      cost={pickCost(room.room)}
      busy={busy}
      seeded={seeded(p)}
      onPick={(edit) => onPick(p, maker, edit)}
      onSeed={() => toggleSeed(p)}
      onRestore={onRestore}
    />
  )

  return (
    <Dialog open={open} onClose={onClose} title={ROOM_TITLE[room.room] ?? 'Ideas'} wide>
      <div className="space-y-4">
        <p className="text-sm text-muted">
          <span className="font-semibold text-fg">Pick an idea to draw it</span>, or scroll down to{' '}
          <span className="font-semibold text-fg">ask for new ideas</span>. Every idea riffs on a passage of your post; nothing here goes away.
        </p>
        {busy && (
          <div className="sticky top-0 z-10 rounded-xl border border-accent/50 bg-accent-soft px-3 py-2" aria-live="polite">
            <Spinner label={busyLabel || 'Working…'} />
            <p className="mt-0.5 text-xs text-muted">Stay here: the new ideas appear on this board when they are ready.</p>
          </div>
        )}
        <ImageModelPicker id="room-model" value={maker} onChange={setMaker} online={online} image={{ paint_blocked: paintBlocked }} />

        <section aria-labelledby="room-pick" className="space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h3 id="room-pick" className="text-base font-semibold">
              1. Pick an idea
            </h3>
            {(room.ideas_left ?? 0) > 0 && (
              <Button
                size="sm"
                variant="ghost"
                icon={<SkipForward className="size-4" />}
                disabled={busy}
                onClick={() => onNext(maker)}
                title="Draw the best idea not drawn yet; nothing new is pitched"
              >
                Draw next idea
              </Button>
            )}
          </div>
          <ul className="space-y-3" aria-label="Pitched ideas">
            {current && (
              <>
                <SectionLabel>Showing now</SectionLabel>
                {card(current)}
                {room.why && (
                  <li role="presentation" className="-mt-1 list-none text-xs text-muted">
                    Why it won: {room.why}
                  </li>
                )}
              </>
            )}
            {fresh.length > 0 && <SectionLabel>Not drawn yet</SectionLabel>}
            {fresh.map(card)}
            {tried.length > 0 && <SectionLabel>Drawn before (click the picture to bring it back)</SectionLabel>}
            {tried.map(card)}
            {ruledOut.length > 0 && (
              <li role="presentation" className="list-none">
                <button type="button" className="flex items-center gap-1 text-xs text-muted underline" onClick={() => setShowRuledOut(!showRuledOut)}>
                  <ChevronDown className={cx('size-3.5 transition-transform', showRuledOut && 'rotate-180')} aria-hidden />
                  {showRuledOut ? 'Hide' : 'Show'} {ruledOut.length} ruled out
                </button>
              </li>
            )}
            {showRuledOut && ruledOut.map(card)}
          </ul>
          {pitches.length === 0 && <p className="text-sm text-muted">No ideas yet for this image. Ask for some below.</p>}
        </section>

        <section aria-labelledby="room-ask" className="space-y-3 rounded-xl border border-line bg-surface-2/40 p-3">
          <div>
            <h3 id="room-ask" className="text-base font-semibold">
              2. Ask for new ideas
            </h3>
            <p className="text-xs text-muted">
              Tick anything the room should consider; leave it all empty to let it choose. One new round is pitched with all of it in mind.{' '}
              {roundCost(room.room)}
            </p>
          </div>

          <ChipGroup label="Ideas to riff on">
            {ask.seeds.length === 0 ? (
              <span className="text-xs text-muted">None yet: press “Riff on this” on any idea above.</span>
            ) : (
              ask.seeds.map((s) => (
                <Chip key={s.hook} on onClick={() => setAsk({ ...ask, seeds: ask.seeds.filter((x) => x.hook !== s.hook) })} removable>
                  {s.hook.length > 50 ? `${s.hook.slice(0, 49)}…` : s.hook}
                </Chip>
              ))
            )}
          </ChipGroup>

          <ChipGroup label="Directions">
            {STEER_CHIPS.map((steer) => (
              <Chip key={steer} on={ask.steers.includes(steer)} onClick={() => toggleSteer(steer)}>
                {steer}
              </Chip>
            ))}
          </ChipGroup>

          {groups.length > 0 && (
            <div className="space-y-2" role="group" aria-label="Formats to consider">
              <p className="text-sm font-semibold">Formats to consider</p>
              {groups.map(({ group, formats: items }) => (
                <div key={group} className="flex flex-wrap items-center gap-1.5">
                  <span className="w-full text-xs text-muted">{group}</span>
                  {items.map((f) => (
                    <Chip
                      key={f.id}
                      title={f.when_to_use}
                      on={ask.formats.some((x) => x.id === f.id)}
                      onClick={() => toggleFormat(f)}
                      suggested={group === 'Suggested'}
                    >
                      {f.label}
                    </Chip>
                  ))}
                </div>
              ))}
            </div>
          )}

          <Field label="Anything else? (optional)" hint="In your own words: 'about the deploy bit', 'more like the original meme'." htmlFor="room-note">
            <Textarea id="room-note" rows={2} value={ask.text} maxLength={1500} onChange={(e) => setAsk({ ...ask, text: e.target.value })} />
          </Field>

          <div className="flex flex-wrap items-center gap-3">
            <Button size="sm" icon={<RefreshCw className="size-4" />} loading={busy} onClick={pitch}>
              Pitch new ideas
            </Button>
            <p className="min-w-48 flex-1 text-xs text-muted" aria-live="polite">
              {roundSummary(ask)}
            </p>
          </div>
        </section>
      </div>
    </Dialog>
  )
}

function SectionLabel({ children }: { children: string }) {
  return (
    <li role="presentation" className="list-none pt-1 text-xs font-semibold tracking-wide text-muted uppercase">
      {children}
    </li>
  )
}

function ChipGroup({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="space-y-1.5">
      <p className="text-sm font-semibold">{label}</p>
      <div className="flex flex-wrap gap-1.5" role="group" aria-label={label}>
        {children}
      </div>
    </div>
  )
}

/** A toggle chip: pressed = the room considers it. */
function Chip({
  on,
  onClick,
  children,
  title,
  suggested,
  removable,
}: {
  on: boolean
  onClick: () => void
  children: ReactNode
  title?: string
  suggested?: boolean
  removable?: boolean
}) {
  return (
    <button
      type="button"
      aria-pressed={on}
      title={title}
      onClick={onClick}
      className={cx(
        'inline-flex items-center gap-1 rounded-full border px-2.5 py-0.5 text-xs',
        on ? 'border-accent bg-accent-soft font-semibold' : suggested ? 'border-accent/60 hover:border-accent' : 'border-line hover:border-accent',
      )}
    >
      {on && !removable && <Check className="size-3" aria-hidden />}
      {children}
      {removable && <X className="size-3" aria-label="remove" />}
    </button>
  )
}

function PitchCard({
  pitch,
  isNew,
  cost,
  busy,
  seeded,
  onPick,
  onSeed,
  onRestore,
}: {
  pitch: PitchOut
  isNew: boolean
  /** What drawing this idea costs, shown under "Draw this idea". */
  cost: string
  busy?: boolean
  /** The author ticked it to inspire the next round. */
  seeded: boolean
  onPick: (edit?: PitchEdit) => void
  onSeed: () => void
  onRestore?: (version: number) => void
}) {
  const [adjusting, setAdjusting] = useState(false)
  const [hook, setHook] = useState(pitch.hook)
  const [concept, setConcept] = useState(pitch.concept)
  const [words, setWords] = useState<string[]>(pitch.words ?? [])
  const restore = pitch.version !== null && pitch.version !== undefined && !pitch.current && onRestore ? onRestore : null
  return (
    <li className={cx('flex gap-3 rounded-xl border p-3', pitch.current ? 'border-accent' : 'border-line', pitch.ruled_out && 'opacity-60')}>
      {pitch.thumb_url && (
        <button
          type="button"
          disabled={!restore || busy}
          onClick={() => restore && pitch.version != null && restore(pitch.version)}
          title={restore ? 'Bring this version back (no model call)' : undefined}
          className="shrink-0 self-start"
        >
          <img src={pitch.thumb_url} alt={`How "${pitch.hook}" was drawn`} className="w-28 rounded-md border border-line" />
          {restore && <span className="mt-0.5 block text-center text-[11px] text-muted underline">Bring it back</span>}
        </button>
      )}
      <div className="min-w-0 flex-1">
        <div className="flex flex-wrap items-center gap-2">
          <Badge>{pitch.format_label}</Badge>
          {pitch.current && <Badge tone="accent">Showing now</Badge>}
          {isNew && <Badge tone="success">New</Badge>}
          {pitch.tried && !pitch.current && <Badge>Tried</Badge>}
          {pitch.edited && <Badge>Your edit</Badge>}
          {pitch.ruled_out && <Badge tone="danger">Ruled out</Badge>}
          {pitch.score !== null && pitch.score !== undefined && <span className="ml-auto text-sm font-semibold">{scoreLabel(pitch.score)}</span>}
        </div>
        {adjusting ? (
          <form
            className="mt-2 space-y-2"
            onSubmit={(e) => {
              e.preventDefault()
              onPick({ hook: hook.trim(), concept: concept.trim(), words: words.length ? words.map((w) => w.trim()) : undefined })
            }}
          >
            <Field label="The idea in a line" htmlFor={`hook-${pitch.index}`}>
              <Input id={`hook-${pitch.index}`} value={hook} maxLength={300} onChange={(e) => setHook(e.target.value)} />
            </Field>
            {pitch.concept && (
              <Field label="The picture" htmlFor={`concept-${pitch.index}`}>
                <Textarea id={`concept-${pitch.index}`} rows={2} value={concept} maxLength={1200} onChange={(e) => setConcept(e.target.value)} />
              </Field>
            )}
            {words.map((word, i) => (
              <Field key={i} label={`Words ${i + 1}`} htmlFor={`words-${pitch.index}-${i}`}>
                <Input id={`words-${pitch.index}-${i}`} value={word} onChange={(e) => setWords(words.map((w, k) => (k === i ? e.target.value : w)))} />
              </Field>
            ))}
            <div className="flex gap-2">
              <Button size="sm" type="submit" icon={<Lightbulb className="size-4" />} disabled={!hook.trim()}>
                Draw it with my changes
              </Button>
              <Button size="sm" variant="ghost" onClick={() => setAdjusting(false)}>
                Cancel
              </Button>
            </div>
          </form>
        ) : (
          <>
            <p className="mt-2 text-sm font-medium">{pitch.hook}</p>
            {pitch.concept && <p className="mt-1 text-sm text-muted">{pitch.concept}</p>}
            {(pitch.words ?? []).length > 0 && <p className="mt-1 text-sm">“{(pitch.words ?? []).join(' / ')}”</p>}
            {pitch.anchor && (
              <p className="mt-1 text-xs text-muted">
                Riffs on: “{pitch.anchor}”{!pitch.anchored && ' (not found in the post)'}
              </p>
            )}
            {pitch.reads_as && <p className="mt-1 text-xs text-muted">The judge read the drawing as: {pitch.reads_as}</p>}
            {pitch.note && <p className="mt-1 text-xs text-muted">Judge: {pitch.note}</p>}
            <div className="mt-2 flex flex-wrap gap-2">
              {!pitch.current && (
                <Button size="sm" variant="secondary" icon={<Lightbulb className="size-4" />} disabled={busy} onClick={() => onPick()}>
                  Draw this idea
                </Button>
              )}
              <Button size="sm" variant="ghost" icon={<PencilLine className="size-4" />} disabled={busy} onClick={() => setAdjusting(true)}>
                Adjust
              </Button>
              <Button
                size="sm"
                variant="ghost"
                aria-pressed={seeded}
                icon={seeded ? <Check className="size-4" /> : <Sparkles className="size-4" />}
                onClick={onSeed}
                title="Add this idea to “Ask for new ideas” below: the next round riffs on it. Nothing is drawn yet."
              >
                Riff on this
              </Button>
            </div>
            {!pitch.current && <p className="mt-1 text-xs text-muted">Draw this idea: {cost}</p>}
          </>
        )}
      </div>
    </li>
  )
}
