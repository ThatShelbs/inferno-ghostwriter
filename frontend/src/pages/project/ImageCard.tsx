import { useQueryClient } from '@tanstack/react-query'
import {
  ArrowDown,
  ArrowUp,
  Braces,
  ChevronDown,
  Code2,
  Database,
  Dices,
  Download,
  FlaskConical,
  FolderGit2,
  History,
  ImagePlus,
  Layers,
  Lightbulb,
  MoreHorizontal,
  PencilLine,
  Presentation,
  Trash2,
  Type,
  Undo2,
  Wand2,
} from 'lucide-react'
import { useId, useState, type ReactNode } from 'react'
import { Link } from 'react-router'

import { errorText } from '../../api/client'
import {
  keys,
  useImageFormats,
  useImageJobs,
  useImageModels,
  useImageMutations,
  useImageSource,
  useProjectMutations,
  useRemixOptions,
  useSettings,
  type RedrawPicks,
  useRepoFigures,
  useSwapRepoFigure,
} from '../../api/hooks'
import type { ImageOut } from '../../api/types.gen'
import { isStopped, useJob } from '../../api/useJob'
import { StopButton } from '../../components/StopButton'
import { Badge, Button, Dialog, Menu, Notice, Spinner, type MenuItem } from '../../components/ui'
import { fullCaption } from '../../lib/article'
import { cx } from '../../lib/cx'
import { canMove, canRemove, currentVersion, dataBadge, forPainter, isSwitchableChart, kindLabel } from '../../lib/imageRoom'
import { buildOnChoices, dependentsOf, remixTwists } from '../../lib/remix'
import { skippedNote, textSyncNote, type TextSyncNote } from '../../lib/textSync'
import { FinalistStrip } from './FinalistStrip'
import { BuildOnDialog, CaptionDialog, EditDialog, RemoveDialog, VersionsDialog } from './ImageDialogs'
import { ImageRoomDialog, type PitchEdit } from './ImageRoomDialog'
import { RedrawDialog } from './RedrawDialog'
import { RepoFigureDialog } from './RepoFigureDialog'
import { SourceDialog } from './SourceDialog'
import { WordsDialog } from './WordsDialog'

/** How a hands-on image names the library its code is about (the server sends the import name). */
const HANDS_ON_LIBRARY: Record<string, string> = {
  matplotlib: 'Matplotlib',
  seaborn: 'Seaborn',
  plotly: 'Plotly',
  altair: 'Altair',
  bokeh: 'Bokeh',
  plotnine: 'plotnine',
  pandas: 'pandas',
}

type Open = 'ideas' | 'redraw' | 'words' | 'edit' | 'caption' | 'versions' | 'build' | 'full' | 'remove' | 'source' | 'repo' | null

/**
 * One image in the post. Every image, whatever its kind, has the same tools. The row under it keeps the everyday
 * ones (Ideas, Redraw with its options, Edit, Versions); the rest sit in More: Words (when it has text), Source, Replace,
 * Builds on (in-body images), Caption, the chart-data switch, Download, View full size, Move and Remove.
 * An upload has them too: it is recreated from its picture when it is edited or redrawn.
 */
export function ImageCard({ projectId, image, images = [] }: { projectId: number; image: ImageOut; images?: ImageOut[] }) {
  const qc = useQueryClient()
  const mutations = useImageMutations(projectId)
  const { restoreRevision } = useProjectMutations(projectId)
  const { data: appSettings } = useSettings()
  // A Real-data chart is drawn by running code, which the author must allow in Settings first.
  const codeOff = appSettings?.allow_code_execution === false
  const models = useImageModels()
  const [jobId, setJobId] = useState<string | null>(null)
  const [open, setOpen] = useState<Open>(null)
  // The hidden file input behind Replace (found by id: the menu item is built during render, where refs are off limits).
  const fileId = useId()
  const pickFile = () => (document.getElementById(fileId) as HTMLInputElement | null)?.click()
  const [textNote, setTextNote] = useState<TextSyncNote | null>(null)
  // Set when a redraw of this image leaves the images that build on it drawn from its old version.
  const [unmatched, setUnmatched] = useState(false)
  // What the running job is doing, in the author's words ("Drawing that idea…").
  const [action, setAction] = useState('')
  // A new version was just put on show: one click brings back the one before it (no model call). Every way of
  // changing the picture (a redraw, a restore from Versions or the ideas board, a finalist, an upload) offers it.
  const [undoTo, setUndoTo] = useState<number | null>(null)
  // The version on show when the running job started (its Undo goes back to it).
  const [before, setBefore] = useState(-1)
  // Why the last job failed (kept after it ends, e.g. the server restarted mid-job and the job was lost).
  const [jobError, setJobError] = useState<string | null>(null)
  // A chart switch is undone through the post's text versions (text, picture and the slot's kind together): which one.
  const [undoRevision, setUndoRevision] = useState<number | null>(null)
  // A post with figures from its repository: any body image can show another of them instead (Swap repo figure).
  const inBody = image.kind !== 'hero' && image.kind !== 'meme'
  const { data: repoFigures = [] } = useRepoFigures(projectId, inBody && (!!image.asset || images.some((i) => !!i.asset)))
  const swapFigure = useSwapRepoFigure(projectId)
  const job = useJob(jobId, (state) => {
    setJobId(null)
    setJobError(state.status === 'failed' && !isStopped(state) ? state.error || 'Something went wrong. Try again.' : null)
    const switched = state.result?.undo === 'revision'
    setTextNote(textSyncNote(state, switched ? 'Use Undo below.' : undefined))
    setUnmatched(((state.result?.dependents as string[] | undefined) ?? []).length > 0)
    // A stop may come after the new picture was already on show (while the text was being matched to it).
    setUndoTo((state.status === 'succeeded' || isStopped(state)) && before >= 0 ? before : null)
    setUndoRevision(switched && state.status === 'succeeded' ? Math.max(0, Number(state.result?.undo_revisions ?? 1) - 1) : null)
    void qc.invalidateQueries({ queryKey: keys.project(projectId) })
  })
  const tracked = [
    mutations.redraw,
    mutations.edit,
    mutations.buildOn,
    mutations.matchDependents,
    mutations.upload,
    mutations.pick,
    mutations.revert,
    mutations.words,
    mutations.source,
    mutations.setReference,
    mutations.clearReference,
    mutations.update,
    mutations.chartData,
    restoreRevision,
    mutations.move,
    mutations.remove,
    swapFigure,
  ]
  // A job started elsewhere that is drawing this image: Image studio, Redraw all, or this card before a reload.
  const elsewhere = useImageJobs(projectId).data?.find((j) => j.id !== jobId && j.image_ids.includes(image.id))
  // Busy from the click on (not only once a job runs), so a double click never starts two jobs.
  const busy = !!jobId || !!elsewhere || tracked.some((m) => m.isPending)
  const busyLabel = (jobId && job.message) || (elsewhere && (elsewhere.stages?.[image.id] || elsewhere.message)) || action || 'Working…'
  const stoppable = jobId ?? elsewhere?.id
  const busyProgress = jobId ? job.progress : elsewhere ? elsewhere.progress : 0
  // Any refused request is shown on the card (a refused redraw used to vanish).
  // Words and Source show a refusal inside their own dialog, beside what the author typed.
  const failed = tracked.find((m) => m !== mutations.words && m.error && !(m === mutations.source && open === 'source'))
  const clearErrors = () => tracked.forEach((m) => m.reset())
  const upload = image.provider === 'upload'
  const editable = !['placeholder', ''].includes(image.provider)
  const room = image.room ?? null
  const formats = useImageFormats(room?.room ?? 'body', image.kind, open === 'ideas' && !!room)
  const remixOptions = useRemixOptions(open === 'redraw')
  const source = useImageSource(image.id, image.url ?? '', open === 'source')
  // A hands-on data viz picture is whatever the code above it draws: no pitches, remixes or words, just rerun and edit the code.
  const handsOn = image.kind === 'hands_on_viz'
  const needsCodeSetting = handsOn && image.status === 'error' && /run example code/i.test(image.error ?? '')
  // Images that build on each other share one source, so they look like the same data taken further.
  const bases = buildOnChoices(image, images)
  const base = images.find((other) => other.slot_id === image.builds_on)
  const dependents = dependentsOf(image, images)
  const nameOf = (slotId: string) => {
    const other = images.find((i) => i.slot_id === slotId)
    return other ? `${kindLabel(other)} "${other.caption || other.purpose}"` : slotId
  }
  const shown = currentVersion(image)
  const started = (label: string) => (j: { id: string }) => {
    setAction(label)
    setUndoTo(null)
    setUndoRevision(null)
    setJobError(null)
    setTextNote(null)
    setBefore(shown)
    setJobId(j.id)
  }
  // A change that is saved at once (no job): its Undo goes back to the version on show before it. When what the
  // picture shows changed, the server matches the text around it in a job the card follows like a redraw.
  const followed = (label: string, from: number) => (out: ImageOut) => {
    setUndoTo(from >= 0 ? from : null)
    setUndoRevision(null)
    setTextNote(skippedNote(out.text_skipped ?? ''))
    if (out.text_job_id) {
      setBefore(from)
      setAction(label)
      setJobId(out.text_job_id)
    }
  }
  /** Start a redraw. `keepOpen` leaves the ideas board open, so the author watches the new round land on it. */
  const redraw = (rethink: boolean, picks: RedrawPicks = {}, label = upload ? 'Recreating your picture…' : 'Redrawing…', keepOpen = false) => {
    if (!keepOpen) setOpen(null)
    clearErrors()
    mutations.redraw.mutate({ id: image.id, rethink, ...picks }, { onSuccess: started(label) })
  }
  // A Real-data chart (code run on a real dataset) and an Illustrative chart (made-up values that show the idea) are two
  // honest ways to make the same chart; either can be switched to the other.
  const switchData = () => {
    const mode = handsOn ? 'illustrative' : 'real'
    setOpen(null)
    clearErrors()
    mutations.chartData.mutate(
      { image_ids: [image.id], mode },
      { onSuccess: started(mode === 'real' ? 'Writing an example on a real dataset…' : 'Drawing an illustrative chart…') },
    )
  }
  const restore = (index: number) => {
    setOpen(null)
    clearErrors()
    setAction('Bringing that version back…')
    mutations.revert.mutate({ id: image.id, index }, { onSuccess: followed('Matching the text to that version…', shown) })
  }
  const pickFinalist = (index: number) => {
    clearErrors()
    setAction('Showing that finalist…')
    mutations.pick.mutate({ id: image.id, index }, { onSuccess: followed('Matching the text to that finalist…', shown) })
  }
  const undo = () => {
    if (undoRevision === null) return undoTo !== null && restore(undoTo)
    clearErrors()
    setAction('Undoing the switch…')
    restoreRevision.mutate(undoRevision, {
      onSuccess: () => {
        setUndoTo(null)
        setUndoRevision(null)
        setTextNote(null)
        void qc.invalidateQueries({ queryKey: keys.project(projectId) })
      },
    })
  }
  const move = (direction: 'up' | 'down') => {
    clearErrors()
    setAction(direction === 'up' ? 'Moving it up…' : 'Moving it down…')
    mutations.move.mutate({ id: image.id, direction })
  }
  const slots = room?.slots ?? []
  const origin = dataBadge(image)
  const label = image.kind === 'hero' && room?.format_label ? `Opening image · ${room.format_label}` : kindLabel(image)
  const undoable = undoTo !== null && !busy && undoTo < image.history.length && undoTo !== shown

  // Everything that is not an everyday action. Each item says what it does in words (no hover tooltips on touch screens).
  const more: MenuItem[] = []
  if (handsOn) {
    more.push({
      label: 'Rerun code',
      icon: <Dices className="size-4" />,
      hint: 'Run the code above again and keep the chart it draws',
      onSelect: () => redraw(false, {}, 'Running the code…'),
    })
  }
  if (!handsOn && slots.length > 0) {
    more.push({
      label: 'Words',
      icon: <Type className="size-4" />,
      hint:
        image.provider === 'gpt-image'
          ? 'Retype the text exactly; ChatGPT repaints the picture with your words'
          : 'Retype the text exactly; the picture stays and no model is asked',
      onSelect: () => {
        mutations.words.reset()
        setOpen('words')
      },
    })
  }
  if (image.source) {
    more.push({
      label: 'Source',
      icon: <Braces className="size-4" />,
      hint: `See and edit what made it: ${image.source.label}, the brief and the judge’s notes`,
      onSelect: () => {
        mutations.source.reset()
        mutations.update.reset()
        setOpen('source')
      },
    })
  }
  if (isSwitchableChart(image)) {
    more.push({
      label: handsOn ? 'Use illustrative data' : 'Use real data',
      icon: handsOn ? <FlaskConical className="size-4" /> : <Database className="size-4" />,
      hint: handsOn
        ? 'Make it an Illustrative chart from made-up values; the code above it and its lead-in leave the post'
        : codeOff
          ? 'Needs “Run example code” in Settings: a Real-data chart is drawn by running code'
          : 'Make it a Real-data chart: a short example on a real dataset is added above it and run',
      disabled: !handsOn && codeOff,
      onSelect: switchData,
    })
  }
  more.push({
    label: 'Replace',
    icon: <ImagePlus className="size-4" />,
    hint: 'Use your own picture; you can still edit it, redraw it and build on it',
    onSelect: pickFile,
  })
  if (inBody && repoFigures.length > 0) {
    more.push({
      label: 'Swap repo figure',
      icon: <FolderGit2 className="size-4" />,
      hint: 'Show another figure from the post’s repository here, as it is',
      onSelect: () => {
        swapFigure.reset()
        setOpen('repo')
      },
    })
  }
  if (bases.length > 0 || base) {
    more.push({
      label: 'Builds on',
      icon: <Layers className="size-4" />,
      hint: 'Draw it from an earlier image: same data, colors and shapes',
      onSelect: () => {
        mutations.buildOn.reset()
        setOpen('build')
      },
    })
  }
  more.push({ label: 'Caption & alt text', icon: <PencilLine className="size-4" />, hint: 'Caption, credit and alt text', onSelect: () => setOpen('caption') })
  if (image.url) {
    more.push({ label: 'Download PNG', icon: <Download className="size-4" />, href: image.url, download: `${image.slot_id}.png` })
  }
  if (image.has_svg) {
    more.push({
      label: 'Download SVG',
      icon: <Code2 className="size-4" />,
      hint: 'The drawing as editable vector source',
      href: `/api/images/${image.id}/svg`,
      download: `${image.slot_id}.svg`,
    })
  }
  if (image.has_pptx) {
    more.push({
      label: 'Download PowerPoint',
      icon: <Presentation className="size-4" />,
      hint: 'The slide this image was designed as, to edit or present in PowerPoint',
      href: `/api/images/${image.id}/pptx`,
      download: `${image.slot_id}.pptx`,
    })
  }
  if (image.source?.kind === 'vega') {
    more.push({
      label: 'Download chart spec',
      icon: <Braces className="size-4" />,
      hint: 'The chart as a Vega-Lite spec, with its colors and fonts, to open in any Vega editor',
      href: `/api/images/${image.id}/source/file`,
      download: `${image.slot_id}.vl.json`,
    })
  }
  if (canMove(image)) {
    more.push(
      { label: 'Move up', icon: <ArrowUp className="size-4" />, hint: 'To the previous paragraph break', onSelect: () => move('up') },
      { label: 'Move down', icon: <ArrowDown className="size-4" />, hint: 'To the next paragraph break', onSelect: () => move('down') },
    )
  }
  if (canRemove(image)) {
    more.push({
      label: 'Remove image',
      icon: <Trash2 className="size-4" />,
      hint: 'Take it out of the post (Undo brings it back)',
      danger: true,
      onSelect: () => {
        mutations.remove.reset()
        setOpen('remove')
      },
    })
  }

  // The quieter notes about the picture, folded under "About this image" so the card stays calm.
  const about: { key: string; node: ReactNode }[] = []
  // What the judge saw in the picture on show (also its alt text): a check that it reads as meant, kept with the quiet notes.
  const readsAs = (image.finalists ?? []).find((f) => f.current)?.reads_as
  if (room?.unjudged) about.push({ key: 'unjudged', node: <p aria-label="Not compared by the judge">{room.unjudged}</p> })
  if (readsAs) about.push({ key: 'reads', node: <p aria-label="What the judge saw in it">Reads as: {readsAs}</p> })
  if (room?.taste) about.push({ key: 'taste', node: <p aria-label="How your earlier images steered it">{room.taste}</p> })
  if (room?.why) {
    about.push({
      key: 'why',
      node: <p aria-label="Why the judge picked this one">Why this one: {/[.!?]$/.test(room.why) ? room.why : `${room.why}.`}</p>,
    })
  }
  if (image.kind === 'chart' && image.data_origin === 'illustrative') {
    about.push({
      key: 'origin',
      node: (
        <p aria-label="Where this chart's numbers come from">
          Illustrative chart: made-up values that show the idea. Use real data (under More) to draw it by running code on a real dataset.
        </p>
      ),
    })
  }
  if (handsOn && image.hands_on) {
    about.push({
      key: 'code',
      node: (
        <p aria-label="The code behind this picture">
          Real-data chart: drawn by running the code above ({image.hands_on.lines} lines
          {image.hands_on.library ? ` of ${HANDS_ON_LIBRARY[image.hands_on.library] ?? image.hands_on.library}` : ''},{' '}
          {image.hands_on.chars.toLocaleString('en-US')} characters)
        </p>
      ),
    })
  }
  if (image.remix && (image.remix.brainstormed || image.remix.tweaks.length > 0)) {
    about.push({
      key: 'remix',
      node: (
        <p aria-label="What the last redraw tried">
          {image.remix.brainstormed && image.remix.improvements[0] ? `Last redraw set out to: ${image.remix.improvements[0].replace(/\.$/, '')}. ` : ''}
          {remixTwists(image.remix) ? `Tried ${remixTwists(image.remix)}.` : ''}
        </p>
      ),
    })
  }
  if (image.reference_url) about.push({ key: 'reference', node: <p>Style reference on: every draw aims for its look.</p> })
  if (image.aspect) about.push({ key: 'aspect', node: <p>Shape: {image.aspect}, as you chose it in Redraw options.</p> })
  if (image.freeform) {
    about.push({ key: 'freeform', node: <p>Freeform is on: the house style rules are off for this image. Turn it off in Redraw options or Edit.</p> })
  }
  if ((image.palette ?? []).length > 0) {
    about.push({ key: 'palette', node: <p>Drawn in its own colors ({(image.palette ?? []).join(' ')}). Change them in Source or Redraw options.</p> })
  }
  if ((image.kept_colors ?? []).length > 0) {
    about.push({ key: 'kept', node: <p>Colors you asked for are kept in every redraw: {(image.kept_colors ?? []).join(' ')}.</p> })
  }
  if (base) about.push({ key: 'base', node: <p>Builds on the {nameOf(base.slot_id)}: same data and look, taken further.</p> })
  if (room?.fallback_from) {
    about.push({
      key: 'fallback',
      node: <p>The first pick ({room.fallback_from}) could not be drawn, so this is the next best idea. Open Ideas to see them all.</p>,
    })
  }
  if (room && (room.sources ?? []).length > 0) {
    about.push({
      key: 'sources',
      node: (
        <p>
          Sources:{' '}
          {(room.sources ?? []).map((source, i) => (
            <span key={source.title}>
              {i > 0 && '; '}
              {source.url ? (
                <a href={source.url} target="_blank" rel="noreferrer" className="underline">
                  {source.title}
                </a>
              ) : (
                source.title
              )}
            </span>
          ))}
        </p>
      ),
    })
  }
  if (image.kind === 'screenshot' && image.provider === 'claude-svg') {
    about.push({ key: 'mock', node: <p>Claude drew this mock screen. Use Replace (under More) if you have the real screenshot.</p> })
  }

  return (
    <figure className="group my-8 font-sans not-italic">
      {/* The opening image is the thumbnail and often carries a headline, so its label sits above it, not on it. */}
      {image.kind === 'hero' && (
        <div className="mb-2 flex justify-center gap-1.5">
          <Badge tone="accent">{label}</Badge>
          {origin && <DataBadge origin={origin} />}
        </div>
      )}
      <div className="relative overflow-hidden rounded-xl border border-line bg-sunken">
        {image.url ? (
          // The picture itself opens it full size: one obvious place to look closer, no menu item needed.
          <button
            type="button"
            className="block w-full cursor-zoom-in"
            aria-label={image.alt ? `View full size: ${image.alt}` : 'View full size'}
            title="View full size"
            onClick={() => setOpen('full')}
          >
            <img
              src={image.url}
              alt={image.alt}
              width={image.width || undefined}
              height={image.height || undefined}
              className={cx('mx-auto h-auto max-h-[75vh] w-full object-contain', busy && 'opacity-40')}
            />
          </button>
        ) : (
          <div className="flex aspect-video items-center justify-center p-6 text-center text-sm text-muted">
            {image.status === 'pending' ? <Spinner label="Creating image…" /> : image.purpose}
          </div>
        )}
        {busy && (
          <div className="absolute inset-0 flex items-center justify-center">
            <span className="flex flex-col items-center gap-2 rounded-2xl bg-surface px-4 py-2 shadow">
              <Spinner label={busyLabel} />
              {busyProgress > 0 && (
                <span
                  className="block h-1 w-full overflow-hidden rounded-full bg-surface-2"
                  role="progressbar"
                  aria-label="Image progress"
                  aria-valuenow={Math.round(busyProgress * 100)}
                >
                  <span
                    className="flame-bar block h-full rounded-full transition-[width] duration-500"
                    style={{ width: `${Math.round(busyProgress * 100)}%` }}
                  />
                </span>
              )}
              {stoppable && (
                <StopButton
                  key={stoppable}
                  jobId={stoppable}
                  label={(elsewhere?.image_ids.length ?? 0) > 1 ? 'Stop all images' : 'Stop'}
                  title="Stop drawing and keep the picture that was here"
                />
              )}
            </span>
          </div>
        )}
        {image.kind !== 'hero' && (
          <div className="absolute top-2 left-2 flex gap-1.5">
            <Badge tone="accent">{upload ? `${label} · your picture` : label}</Badge>
            {origin && !upload && <DataBadge origin={origin} />}
          </div>
        )}
      </div>

      {fullCaption(image) && <figcaption className="mt-2 text-center text-sm text-muted">{fullCaption(image)}</figcaption>}
      <FinalistStrip finalists={image.finalists ?? []} disabled={busy} onPick={pickFinalist} />
      {image.status === 'error' && (
        <Notice tone="error">
          {image.error}
          {needsCodeSetting && (
            <>
              {' '}
              <Link to="/settings" className="font-semibold underline">
                Open Settings
              </Link>
            </>
          )}
        </Notice>
      )}
      {image.status === 'ready' && image.error && !busy && !jobError && (
        <Notice tone="warn" title="Your last change could not be made">
          {image.error} The picture on show is unchanged.
        </Notice>
      )}
      {image.room?.paint_note && !busy && !jobError && (
        <div className="mt-2">
          <Notice tone="warn" title="Drawn by code this time">
            {image.room.paint_note}, so code drew this picture.
            {!image.paint_blocked && (
              <Button
                size="sm"
                variant="secondary"
                className="mt-2"
                icon={<Dices className="size-4" />}
                onClick={() => redraw(image.kind === 'meme', { model: 'codex-paint', improve: false }, 'Painting it…')}
              >
                Paint it now
              </Button>
            )}
          </Notice>
        </div>
      )}
      {handsOn && image.hands_on?.stale && !busy && (
        <div className="mt-2">
          <Notice tone="warn" title="The code above changed since this picture was made">
            <Button size="sm" variant="secondary" className="mt-2" icon={<Dices className="size-4" />} onClick={() => redraw(false, {}, 'Running the code…')}>
              Rerun code
            </Button>
          </Notice>
        </div>
      )}
      {jobError && !busy && <Notice tone="error">{jobError}</Notice>}
      {failed?.error && <Notice tone="error">{errorText(failed.error)}</Notice>}
      {(undoable || (undoRevision !== null && !busy)) && (
        <p className="mt-1 text-center text-xs text-muted" aria-label="Undo">
          {undoRevision !== null ? 'Chart switched.' : 'New version on show.'}{' '}
          <button
            type="button"
            className="inline-flex items-center gap-0.5 font-semibold underline"
            onClick={undo}
            title={
              undoRevision !== null ? 'Bring back the chart, its code and the text as they were before the switch' : 'Bring back the version on show before'
            }
          >
            <Undo2 className="size-3" aria-hidden />
            Undo
          </button>
        </p>
      )}
      {textNote && !busy && (
        <div className="mt-2">
          <Notice tone={textNote.tone} title="Text updated to match">
            {textNote.text}
          </Notice>
        </div>
      )}
      {unmatched && dependents.length > 0 && !busy && (
        <div className="mt-2">
          <Notice tone="warn" title="Other images build on this one">
            <p>
              {dependents.map(nameOf).join(', ')} {dependents.length === 1 ? 'was' : 'were'} drawn from the previous version.
            </p>
            <Button
              size="sm"
              variant="secondary"
              className="mt-2"
              icon={<Layers className="size-4" />}
              loading={mutations.matchDependents.isPending}
              onClick={() =>
                mutations.matchDependents.mutate(image.id, {
                  onSuccess: (j) => {
                    setUnmatched(false)
                    started('Redrawing the images that build on it…')(j)
                  },
                })
              }
            >
              Redraw {dependents.length === 1 ? 'it' : 'them'} to match
            </Button>
          </Notice>
        </div>
      )}
      {about.length > 0 && !busy && (
        <details className="mx-auto mt-1 max-w-prose text-center text-xs text-muted">
          <summary className="inline-flex cursor-pointer items-center gap-1 font-semibold hover:text-fg">
            <ChevronDown className="size-3.5" aria-hidden />
            About this image
          </summary>
          <div className="mt-1 space-y-1">
            {about.map(({ key, node }) => (
              <div key={key}>{node}</div>
            ))}
          </div>
        </details>
      )}

      <div className="mt-3 flex flex-wrap items-center justify-center gap-2" aria-label={`Actions for ${kindLabel(image)}`}>
        {!handsOn && (
          <Button
            size="sm"
            variant="secondary"
            icon={<Lightbulb className="size-4" />}
            onClick={() => (room ? setOpen('ideas') : redraw(true, { pitch: true }, 'Pitching ideas…'))}
            disabled={busy}
            title="Every idea pitched for this image: pick one, adjust one, pitch new ones or try another format"
          >
            Ideas
          </Button>
        )}
        {!handsOn && (
          <span className="inline-flex">
            <Button
              size="sm"
              variant="secondary"
              icon={<Dices className="size-4" />}
              className="rounded-r-none"
              onClick={() => redraw(false)}
              disabled={busy}
              title={
                upload
                  ? 'Draw your picture again in this post’s style (then you can edit it and build on it)'
                  : 'Redraw the same idea, better: Claude critiques it first and fixes its weakest point'
              }
            >
              Redraw
            </Button>
            <Button
              size="sm"
              variant="secondary"
              className="rounded-l-none border-l-0 px-1.5"
              icon={<ChevronDown className="size-4" />}
              onClick={() => setOpen('redraw')}
              disabled={busy}
              aria-label="Redraw options"
              title="Keep the idea, steer the redraw: a note, pins, the shape or a style reference"
            />
          </span>
        )}
        {(editable || handsOn) && (
          <Button
            size="sm"
            variant="secondary"
            icon={<Wand2 className="size-4" />}
            onClick={() => setOpen('edit')}
            disabled={busy}
            title={
              handsOn
                ? 'Tell Claude what to change in the code; it updates the post and runs it again'
                : upload
                  ? 'Change only this: say what to change in your picture; it is recreated with the change'
                  : 'Change only this: tell Claude what to change; the rest stays'
            }
          >
            {handsOn ? 'Edit code' : 'Edit'}
          </Button>
        )}
        {image.history.length > 1 && (
          <Button
            size="sm"
            variant="secondary"
            icon={<History className="size-4" />}
            onClick={() => setOpen('versions')}
            disabled={busy}
            title="Every picture this image has had, runners-up and earlier drafts included: bring any back, free"
          >
            Versions ({image.history.length})
          </Button>
        )}
        <Menu label={`More actions for ${kindLabel(image)}`} icon={<MoreHorizontal className="size-4" />} items={more} disabled={busy}>
          More
        </Menu>
        <input
          id={fileId}
          type="file"
          accept="image/*"
          className="hidden"
          aria-label="Upload replacement image"
          onChange={(e) => {
            const file = e.target.files?.[0]
            if (file) {
              clearErrors()
              setAction('Uploading your picture…')
              mutations.upload.mutate({ id: image.id, file }, { onSuccess: followed('Reading your picture…', shown) })
            }
            e.target.value = ''
          }}
        />
      </div>

      {room && open === 'ideas' && (
        <ImageRoomDialog
          open
          onClose={() => setOpen(null)}
          room={room}
          formats={forPainter(formats.data ?? [], models)}
          paintBlocked={image.ideas_paint_blocked}
          busy={busy}
          busyLabel={(jobId && job.message) || action}
          onPick={(pitch, model, edit?: PitchEdit) =>
            redraw(false, { concept: pitch.index, pitchHook: pitch.hook, conceptEdit: edit, model }, `Drawing: ${(edit?.hook || pitch.hook).slice(0, 60)}…`)
          }
          onNext={(model) => redraw(true, { model }, 'Drawing the next idea…')}
          onPitch={(note, model) => redraw(true, { pitch: true, note, model }, 'Pitching new ideas…', true)}
          onFormat={(id, note, model) => redraw(false, { format: id, note, model }, 'Drawing it in that format…', true)}
          onRestore={restore}
          online={models}
        />
      )}
      {open === 'words' && (
        <WordsDialog
          open
          onClose={() => setOpen(null)}
          slots={slots}
          painted={image.provider === 'gpt-image'}
          saving={mutations.words.isPending}
          error={mutations.words.error ? errorText(mutations.words.error) : null}
          onSave={(words) =>
            mutations.words.mutate(
              { id: image.id, words },
              {
                onSuccess: (out) => {
                  setOpen(null)
                  followed('Matching the text to the new words…', shown)(out)
                },
              },
            )
          }
        />
      )}
      {open === 'redraw' && (
        <RedrawDialog
          open
          onClose={() => setOpen(null)}
          image={image}
          dimensions={remixOptions.data ?? []}
          onRedraw={(tweaks, improve, note, model, aspect, compare, rules) =>
            redraw(false, { tweaks, improve, note, model, aspect, compare, ...rules }, compare ? `Drawing it with ${compare.length} models…` : undefined)
          }
          online={models}
          referenceUrl={image.reference_url}
          onReference={(file) => mutations.setReference.mutate({ id: image.id, file })}
          onClearReference={() => mutations.clearReference.mutate(image.id)}
        />
      )}
      {open === 'repo' && (
        <RepoFigureDialog
          figures={repoFigures}
          current={image.asset ?? ''}
          pending={swapFigure.isPending}
          onClose={() => setOpen(null)}
          onPick={(asset) => {
            clearErrors()
            setAction('Placing the figure…')
            swapFigure.mutate(
              { id: image.id, asset },
              {
                onSuccess: (out) => {
                  setOpen(null)
                  followed('Matching the text to the figure…', shown)(out)
                },
              },
            )
          }}
        />
      )}
      {open === 'build' && (
        <BuildOnDialog
          image={image}
          bases={bases}
          labelOf={(other) => `${kindLabel(other)}${other.provider === 'upload' ? ' (your picture)' : ''}: ${other.caption || other.purpose}`}
          mutations={mutations}
          onClose={() => setOpen(null)}
          onJob={(id) => started('Building on it…')({ id })}
        />
      )}
      {open === 'versions' && <VersionsDialog image={image} pending={mutations.revert.isPending} onRestore={restore} onClose={() => setOpen(null)} />}
      {open === 'edit' && (
        <EditDialog
          image={image}
          mutations={mutations}
          onClose={() => setOpen(null)}
          onJob={(id) => started(upload ? 'Recreating your picture with the change…' : 'Editing…')({ id })}
          online={models}
          onWords={
            !handsOn && slots.length > 0
              ? () => {
                  mutations.words.reset()
                  setOpen('words')
                }
              : undefined
          }
        />
      )}
      {open === 'source' && (
        <SourceDialog
          image={image}
          source={source.data}
          loadError={source.error ? errorText(source.error) : null}
          saving={mutations.source.isPending}
          error={mutations.source.error ? errorText(mutations.source.error) : null}
          briefSaving={mutations.update.isPending}
          onBrief={(prompt) => mutations.update.mutate({ id: image.id, prompt }, { onSuccess: () => void source.refetch() })}
          onApply={(change) => {
            setAction(change.text === null ? 'Drawing it in your colors…' : 'Drawing your source…')
            mutations.source.mutate(
              { id: image.id, ...change },
              {
                onSuccess: (out) => {
                  setOpen(null)
                  // A painting is painted from the prompt in a job; everything else is already redrawn.
                  if (out.job_id) started('Painting from your prompt…')({ id: out.job_id })
                  else followed('Matching the text to your change…', shown)(out)
                },
              },
            )
          }}
          onClose={() => {
            // A refusal belongs to what was typed in the dialog: it does not follow the author back to the card.
            mutations.source.reset()
            setOpen(null)
          }}
        />
      )}
      {open === 'caption' && <CaptionDialog image={image} mutations={mutations} onClose={() => setOpen(null)} />}
      {open === 'remove' && <RemoveDialog image={image} mutations={mutations} onClose={() => setOpen(null)} />}
      {open === 'full' && image.url && (
        <Dialog open onClose={() => setOpen(null)} title={image.caption.trim() || kindLabel(image)} huge>
          <img src={image.url} alt={image.alt} className="mx-auto h-auto max-h-[80vh] w-full object-contain" />
          <p className="mt-2 text-center text-xs text-muted">
            {image.width && image.height ? `${image.width} × ${image.height} px` : ''}
            {image.credit ? ` · ${image.credit}` : ''}
          </p>
        </Dialog>
      )}
    </figure>
  )
}

/** Where an image's numbers come from, with the longer explanation on hover. */
function DataBadge({ origin }: { origin: { label: string; hint: string } }) {
  return (
    <span title={origin.hint} aria-label={`Data: ${origin.label}. ${origin.hint}`}>
      <Badge tone="neutral">{origin.label}</Badge>
    </span>
  )
}
