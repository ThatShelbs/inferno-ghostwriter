import { useQueryClient } from '@tanstack/react-query'
import { Dices, Eye, FileDown, PencilLine, Pin, Redo2, RefreshCw, Save, Undo2, X } from 'lucide-react'
import { useEffect, useRef, useState, type ReactNode } from 'react'
import { Link, useParams, useSearchParams } from 'react-router'

import { errorText } from '../../api/client'
import { keys, useABTestMutations, usePersonas, useProject, useProjectMutations } from '../../api/hooks'
import type { JobOut, ProjectOut } from '../../api/types.gen'
import { isStopped, useJob, type Critique, type JobState } from '../../api/useJob'
import { EditableArticle } from '../../components/EditableArticle'
import { SectionActions, SectionToolbar, type SectionAction, type SectionRun } from '../../components/SectionToolbar'
import { StopButton } from '../../components/StopButton'
import { Tabs, type TabItem } from '../../components/tabs'
import { useToast } from '../../components/useToast'
import { panelDomId, tabDomId } from '../../lib/tabs'
import { Badge, Button, Card, Input, Notice, ProgressBar, Spinner, Textarea } from '../../components/ui'
import { cx } from '../../lib/cx'
import { useHotkey } from '../../lib/hotkeys'
import { RailGroup } from './RailGroup'
import { referenceForHref } from '../../lib/references'
import { ABCompare } from './ab/ABCompare'
import { ABGenerationView } from './ab/ABGenerationView'
import { ABReveal } from './ab/ABReveal'
import { AuthenticityPanel } from './AuthenticityPanel'
import { HumanizeResult } from './HumanizeResult'
import { BrandKitCard } from './BrandKitCard'
import { EvolutionCard } from './EvolutionCard'
import { ExportDialog } from './ExportDialog'
import { GenerationView } from './GenerationView'
import { InterviewCard } from './InterviewCard'
import { ImageCard } from './ImageCard'
import { ReferenceLink, ReferencesCard } from './ReferencesCard'
import { SeriesCard } from './SeriesCard'
import { SourcesCard } from './SourcesCard'
import { useReferenceActions } from './useReferenceActions'
import { useUndoRedo } from './useUndoRedo'
import { PostSettingsDialog } from './PostSettingsDialog'
import { BriefCard, HistoryCard, ReviseCard } from './RevisePanel'
import { PublishedSyncDialog } from './PublishedSyncDialog'
import { StageControl } from './StageControl'

const MODE_TABS: TabItem<'preview' | 'markdown'>[] = [
  { id: 'preview', label: 'Preview', icon: <Eye className="size-4" aria-hidden /> },
  { id: 'markdown', label: 'Edit Markdown', icon: <PencilLine className="size-4" aria-hidden /> },
]

const FAILED_TITLE: Record<string, string> = {
  tweak_post: 'Could not apply your feedback',
  humanize_post: 'Could not humanize the post',
  enrich_post: 'Could not add references',
  redraw_reference: 'Could not redraw that reference',
  add_image: 'Could not add the image',
  interview: 'Could not write the interview questions',
  chart_data: 'Could not switch the charts',
  add_reference_url: 'Could not add that link',
  run_experiment: 'Could not run the experiment',
  sync_published: 'Could not bring the published version back',
  series_next: 'Could not plan the next part',
}
/** What a banner says while a job other than a full generation changes the post. */
const RUNNING_TITLE: Record<string, string> = {
  tweak_post: 'Applying your feedback…',
  humanize_post: 'Humanizing the whole post…',
  enrich_post: 'Finding references…',
  redraw_reference: 'Finding a new reference…',
  add_reference_url: 'Adding your link…',
  add_image: 'Adding an image…',
  interview: 'Thinking of a few questions for you…',
  ab_decide: 'Making your pick the post…',
  chart_data: 'Switching the charts…',
  run_experiment: 'Running the experiment…',
  sync_published: 'Bringing the published version back…',
  series_next: 'Planning this part…',
}
const PROGRESS_LABEL: Record<string, string> = {
  tweak_post: 'Feedback progress',
  humanize_post: 'Humanize progress',
  add_image: 'Image progress',
  interview: 'Interview progress',
  ab_decide: 'A/B decision progress',
  enrich_post: 'References progress',
  redraw_reference: 'References progress',
}

const SCORE_LABELS: [keyof Critique, string][] = [
  ['voice', 'Sounds like you'],
  ['tone', 'Tone'],
  ['structure', 'Structure'],
  ['humor_match', 'Humor level'],
  ['education_match', 'Education level'],
  ['skimmability', 'Skimmable'],
  ['image_placement', 'Image placement'],
  ['callbacks', 'Callbacks'],
]

function FidelityPanel({ project }: { project: ProjectOut }) {
  const critique = project.critique as Critique | null
  const score = project.fidelity?.score as number | null | undefined
  return (
    <Card className="space-y-3">
      <h2 className="font-bold">Voice fidelity</h2>
      {typeof score === 'number' && (
        <div>
          <p className="text-3xl font-extrabold tabular-nums">
            {Math.round(score)}
            <span className="text-base font-semibold text-muted">/100</span>
          </p>
          <p className="text-xs text-muted">Measured style match (sentence rhythm, paragraphs, questions, “I/you” rate, headings, images) vs. your posts.</p>
        </div>
      )}
      {critique && (
        <div className="space-y-1.5">
          <p className="text-sm font-semibold">Editor scores before the final revision</p>
          {/* Posts written before a score existed (e.g. callbacks) simply do not show it. */}
          {SCORE_LABELS.filter(([key]) => critique[key] != null).map(([key, label]) => (
            <div key={key} className="flex items-center gap-2 text-sm">
              <span className="w-32 shrink-0 text-muted">{label}</span>
              <div className="h-2 flex-1 overflow-hidden rounded-full bg-surface-2">
                <div className="flame-bar h-full" style={{ width: `${(Number(critique[key]) / 10) * 100}%` }} />
              </div>
              <span className="w-6 text-right tabular-nums">{String(critique[key])}</span>
            </div>
          ))}
        </div>
      )}
      {!critique && score == null && <p className="text-sm text-muted">Scores appear after the post is generated.</p>}
    </Card>
  )
}

export function TitlePicker({ project }: { project: ProjectOut }) {
  const { update, regenerateTitles } = useProjectMutations(project.id)
  const [draft, setDraft] = useState(project.title)
  // When the saved title changes (pick, save, regeneration), reset the edit box to it.
  const [savedTitle, setSavedTitle] = useState(project.title)
  if (savedTitle !== project.title) {
    setSavedTitle(project.title)
    setDraft(project.title)
  }
  const pinned = project.pinned_titles
  const planned = ((project.plan?.title_options as string[] | undefined) ?? []).filter(Boolean)
  // A hand-edited title is not one of the options; show it first so it stays selectable and pinnable.
  const options = project.title && !planned.includes(project.title) ? [project.title, ...planned] : planned
  if (!options.length) return null
  const dirty = draft.trim() !== '' && draft.trim() !== project.title
  const togglePin = (title: string) => update.mutate({ pinned_titles: pinned.includes(title) ? pinned.filter((t) => t !== title) : [...pinned, title] })

  return (
    <Card className="space-y-3">
      <h2 className="font-bold">Title</h2>
      <form
        className="flex gap-2"
        onSubmit={(e) => {
          e.preventDefault()
          if (dirty) update.mutate({ title: draft.trim() })
        }}
      >
        <Input value={draft} onChange={(e) => setDraft(e.target.value)} aria-label="Post title" className="min-w-0 flex-1 text-sm" />
        <Button type="submit" size="sm" disabled={!dirty} loading={update.isPending && dirty} aria-label="Save title">
          Save
        </Button>
      </form>

      <div className="flex items-center justify-between gap-2">
        <h3 className="text-sm font-semibold text-muted">Options</h3>
        <Button
          size="sm"
          variant="ghost"
          icon={<RefreshCw className="size-4" />}
          loading={regenerateTitles.isPending}
          onClick={() => regenerateTitles.mutate()}
          title="Keeps your selected and pinned titles"
        >
          New options
        </Button>
      </div>
      <ul className="space-y-1.5">
        {options.map((title) => {
          const selected = title === project.title
          const isPinned = pinned.includes(title)
          return (
            <li key={title} className="flex items-stretch gap-1">
              <button
                type="button"
                onClick={() => update.mutate({ title })}
                className={cx(
                  'min-w-0 flex-1 rounded-lg border px-3 py-2 text-left text-sm',
                  selected ? 'border-accent bg-accent-soft font-semibold' : 'border-line hover:bg-surface-2',
                )}
                aria-pressed={selected}
              >
                {title}
              </button>
              <button
                type="button"
                onClick={() => togglePin(title)}
                className={cx('shrink-0 rounded-lg px-2', isPinned ? 'text-accent' : 'text-muted hover:text-fg')}
                aria-pressed={isPinned}
                aria-label={isPinned ? `Unpin “${title}”` : `Pin “${title}”`}
                title={isPinned ? 'Pinned: kept when you ask for new options' : 'Pin to keep it when you ask for new options'}
              >
                <Pin className={cx('size-4', isPinned && 'fill-current')} aria-hidden />
              </button>
            </li>
          )
        })}
      </ul>
      <p className="text-xs text-muted">“New options” keeps your selected and pinned titles.</p>
      {regenerateTitles.error && <Notice tone="error">{errorText(regenerateTitles.error)}</Notice>}
    </Card>
  )
}

function DialsSummary({ project, onEdit, disabled }: { project: ProjectOut; onEdit: () => void; disabled: boolean }) {
  const { data: personas } = usePersonas()
  const d = project.resolved_dials as Record<string, string | number>
  if (!d || !d.target_words) return null
  const persona = personas?.find((p) => p.id === project.persona_id)
  return (
    <Card className="space-y-1 text-sm">
      <h2 className="mb-1 font-bold">Settings used</h2>
      <p>
        <span className="text-muted">Length:</span> ~{Number(d.target_words).toLocaleString()} words · <span className="text-muted">Images:</span>{' '}
        {d.image_count} · <span className="text-muted">References:</span> {d.reference_count ?? 0}
      </p>
      <p>
        <span className="text-muted">Humor:</span> {d.humor}/10 · <span className="text-muted">Level:</span> {d.education}
      </p>
      <p>
        <span className="text-muted">Story:</span> {d.storytelling} · <span className="text-muted">Opinion:</span> {d.opinion} ·{' '}
        <span className="text-muted">Formality:</span> {d.formality} · <span className="text-muted">Depth:</span> {d.technical_depth} ·{' '}
        <span className="text-muted">Skim:</span> {d.skimmability}
      </p>
      {d.opening_label && (
        <p>
          <span className="text-muted">Opening image:</span> {d.opening_label}
          {d.opening_note ? ` · "${d.opening_note}"` : ''}
        </p>
      )}
      {d.formula_label && (
        <p>
          <span className="text-muted">Formula:</span> {d.formula_label}
          {d.article_type_detected ? ' (type read from your brief)' : ''}
        </p>
      )}
      {d.image_count_reason && (
        <p>
          <span className="text-muted">Images:</span> {d.image_count_reason}
        </p>
      )}
      {d.hands_on_reason && (
        <p>
          <span className="text-muted">Real-data or Illustrative charts:</span> {d.hands_on_reason}
          {d.hands_on_blocked && (
            <>
              {' '}
              <Link to="/settings" className="font-semibold underline">
                Open Settings
              </Link>
            </>
          )}
        </p>
      )}
      <p>
        <span className="text-muted">Topic:</span> {d.topic} · <span className="text-muted">For:</span> {String(d.platform)}
      </p>
      {d.audience && (
        <p>
          <span className="text-muted">Audience:</span> {d.audience}
        </p>
      )}
      <p className="text-muted">
        {persona ? `${persona.name} · ` : ''}
        {project.voice_profile_version ? `voice profile v${project.voice_profile_version}` : ''}
      </p>
      <Button
        size="sm"
        variant="ghost"
        icon={<Dices className="size-4" />}
        disabled={disabled}
        title="Open the settings, shuffle or change the formula, and regenerate"
        onClick={onEdit}
      >
        Try another formula
      </Button>
    </Card>
  )
}

interface EditorProps {
  project: ProjectOut
  /** Shown above the post, e.g. tweak progress or what the last tweak changed. */
  banner?: ReactNode
  /** A job is changing the post: it stays visible but cannot be changed. */
  busy: boolean
  onRegenerate: () => void
  /** Write the post twice and compare them blind (A/B Test Mode). */
  onABTest: () => void
  onOpenSettings: () => void
  onTweakStarted: (job: JobOut) => void
}

function Editor({ project, banner, busy, onRegenerate, onABTest, onOpenSettings, onTweakStarted }: EditorProps) {
  const qc = useQueryClient()
  const { update, rewrite, addImage } = useProjectMutations(project.id)
  const referenceActions = useReferenceActions(project.id, { busy, onJobStarted: onTweakStarted })
  const [mode, setMode] = useState<'preview' | 'markdown'>('preview')
  const [text, setText] = useState(project.markdown)
  const [selection, setSelection] = useState('')
  const [pendingAction, setPendingAction] = useState<SectionAction | null>(null)
  const [exportOpen, setExportOpen] = useState(false)
  const [syncOpen, setSyncOpen] = useState(false)
  const textarea = useRef<HTMLTextAreaElement>(null)
  const preview = useRef<HTMLDivElement>(null)
  const dirty = text !== project.markdown
  // Text is being edited right in the preview.
  const [editing, setEditing] = useState(false)
  const toast = useToast()
  const history = useUndoRedo(project, { blocked: busy || dirty || editing, hotkeys: !editing })
  const stopRewrite = useRef<AbortController | null>(null)

  // Unsaved Markdown: ask before the tab is closed or reloaded.
  useEffect(() => {
    if (!dirty) return
    const onLeave = (event: BeforeUnloadEvent) => event.preventDefault()
    window.addEventListener('beforeunload', onLeave)
    return () => window.removeEventListener('beforeunload', onLeave)
  }, [dirty])

  const save = () => update.mutate({ markdown: text }, { onSuccess: () => toast.success('Saved your edits.') })
  const discard = () => {
    if (confirm('Drop your unsaved edits?')) setText(project.markdown)
  }
  const saveInPlace = async (markdown: string) => {
    await update.mutateAsync({ markdown })
    toast.success('Saved your edits.')
  }
  // Ctrl/Cmd+S saves while editing Markdown; elsewhere it falls through to the browser.
  useHotkey(
    'mod+s',
    (event) => {
      event.preventDefault()
      if (dirty && !busy && !update.isPending) save()
    },
    mode === 'markdown',
  )

  // When the saved post changes (save, rewrite, title pick), reset the editor text to it.
  const [savedMarkdown, setSavedMarkdown] = useState(project.markdown)
  if (savedMarkdown !== project.markdown) {
    setSavedMarkdown(project.markdown)
    setText(project.markdown)
  }

  /** Add an image near a highlight: the job finds the nearest paragraph or sentence break and the page follows it. */
  const addImageAt = (source: string) => {
    addImage.mutate(
      { selection: source },
      {
        onSuccess: (job) => {
          setSelection('')
          window.getSelection()?.removeAllRanges()
          onTweakStarted(job)
        },
      },
    )
  }

  const captureSelection = () => {
    const el = textarea.current
    if (el) setSelection(el.value.slice(el.selectionStart, el.selectionEnd))
  }

  /** Regenerate one highlighted section; `source` is the exact slice of the post's Markdown. */
  const regenerate = (source: string, { action, instruction }: SectionRun) => {
    setPendingAction(action)
    const stop = new AbortController()
    stopRewrite.current = stop
    rewrite.mutate(
      { selection: source, action, instruction, signal: stop.signal },
      {
        onError: () => {
          if (!stop.signal.aborted) return
          rewrite.reset() // stopping is not a failure
          toast.show('Stopped. Your text is as it was.')
          // It may have been finished in the same moment: show what the server has.
          void qc.invalidateQueries({ queryKey: keys.project(project.id) })
        },
        onSuccess: () => {
          setSelection('')
          window.getSelection()?.removeAllRanges()
        },
        onSettled: () => setPendingAction(null),
      },
    )
  }

  return (
    <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_20rem]">
      <div className="min-w-0 space-y-4">
        {banner}
        <div className="flex flex-wrap items-center justify-between gap-2">
          <Tabs tabs={MODE_TABS} value={mode} onChange={setMode} label="Editor mode" idPrefix="editor" variant="segmented" />
          <div className="flex flex-wrap items-center gap-2">
            <div className="flex" role="group" aria-label="Undo and redo">
              <Button
                size="sm"
                variant="ghost"
                icon={<Undo2 className="size-4" />}
                aria-label="Undo"
                title={dirty ? 'Save or discard your edits first' : history.undoName ? `Undo ${history.undoName} (Ctrl/Cmd + Z)` : 'Nothing to undo yet'}
                disabled={!history.canUndo}
                loading={history.undoing}
                onClick={history.undo}
              />
              <Button
                size="sm"
                variant="ghost"
                icon={<Redo2 className="size-4" />}
                aria-label="Redo"
                title={history.redoName ? `Redo ${history.redoName} (Ctrl/Cmd + Shift + Z)` : 'Nothing to redo'}
                disabled={!history.canRedo}
                loading={history.redoing}
                onClick={history.redo}
              />
            </div>
            {mode === 'markdown' && dirty && (
              <Button size="sm" variant="ghost" icon={<X className="size-4" />} onClick={discard} disabled={update.isPending} title="Go back to the saved text">
                Discard
              </Button>
            )}
            <div className="hidden gap-2 lg:flex">
              {mode === 'markdown' && (
                <Button size="sm" icon={<Save className="size-4" />} disabled={!dirty || busy} loading={update.isPending} onClick={save} title="Ctrl/Cmd + S">
                  Save
                </Button>
              )}
              <Button size="sm" variant="flame" icon={<FileDown className="size-4" />} onClick={() => setExportOpen(true)} disabled={dirty}>
                Export
              </Button>
            </div>
          </div>
        </div>

        <div role="tabpanel" id={panelDomId('editor', mode)} aria-labelledby={tabDomId('editor', mode)}>
          {mode === 'preview' ? (
            <Card padded={false} className="relative p-6 sm:p-10">
              <p className="mb-6 font-sans text-xs text-muted">
                {busy ? 'You can edit the text again when this is done.' : 'Click any text to edit it. Highlight a passage to rewrite, expand or humanize it.'}
              </p>
              <div ref={preview}>
                <EditableArticle
                  markdown={project.markdown}
                  images={project.images}
                  disabled={busy || rewrite.isPending || addImage.isPending}
                  onSave={saveInPlace}
                  onEditing={setEditing}
                  renderImage={(_slot, image) => (image ? <ImageCard key={image.id} projectId={project.id} image={image} images={project.images} /> : null)}
                  renderLink={(href, children) => {
                    const reference = referenceForHref(project.references, href)
                    return reference ? (
                      <ReferenceLink reference={reference} actions={referenceActions}>
                        {children}
                      </ReferenceLink>
                    ) : undefined
                  }}
                />
              </div>
              {!editing && (
                <SectionToolbar
                  container={preview}
                  markdown={project.markdown}
                  pending={pendingAction}
                  disabled={busy || addImage.isPending}
                  onRun={regenerate}
                  onStop={() => stopRewrite.current?.abort()}
                  onAddImage={addImageAt}
                />
              )}
            </Card>
          ) : (
            <Card padded={false} className="space-y-2 p-3">
              <p className="px-1 text-xs text-muted">
                Keep <code>{'{{image:…}}'}</code> lines where images belong. Select a passage to rewrite, compact, expand or add a source or quote.
              </p>
              <Textarea
                ref={textarea}
                value={text}
                onChange={(e) => setText(e.target.value)}
                onSelect={captureSelection}
                rows={32}
                className="font-mono text-sm"
                aria-label="Post markdown"
              />
              {selection.trim() && (
                <div className="rounded-lg border border-line bg-sunken p-2">
                  {dirty ? (
                    <p className="px-2 py-1 text-sm text-muted">Save your edits first, then regenerate the selection.</p>
                  ) : (
                    <SectionActions
                      pending={pendingAction}
                      disabled={busy || addImage.isPending}
                      onRun={(run) => regenerate(selection, run)}
                      onStop={() => stopRewrite.current?.abort()}
                      onAddImage={() => addImageAt(selection)}
                    />
                  )}
                </div>
              )}
            </Card>
          )}
        </div>
        {update.error && !editing && <Notice tone="error">{errorText(update.error)}</Notice>}
        {rewrite.error && <Notice tone="error">{errorText(rewrite.error)}</Notice>}
        {addImage.error && <Notice tone="error">{errorText(addImage.error)}</Notice>}
      </div>

      <aside className="space-y-4 pb-20 lg:pb-0">
        <RailGroup id="revise" title="Revise" hint="Feedback, history, title" defaultOpen>
          <ReviseCard
            project={project}
            dirty={dirty}
            busy={busy}
            onTweakStarted={onTweakStarted}
            onOpenSettings={onOpenSettings}
            onRegenerate={onRegenerate}
            onABTest={onABTest}
          />
          <TitlePicker project={project} />
          <HistoryCard project={project} busy={busy} dirty={dirty} />
        </RailGroup>
        <RailGroup
          id="series"
          title="Series"
          hint={project.series ? `Part ${project.series.position} of ${project.series.count}: ${project.series.title}` : 'Write the next post after this one'}
          defaultOpen={!!project.series}
        >
          <SeriesCard project={project} busy={busy} />
        </RailGroup>
        <RailGroup id="sources" title="Sources & look" hint="References, brand kit">
          <SourcesCard sources={project.sources ?? []} onEdit={onOpenSettings} disabled={busy} />
          <ReferencesCard project={project} actions={referenceActions} />
          <BrandKitCard project={project} disabled={busy} />
        </RailGroup>
        <RailGroup id="quality" title="Quality checks" hint="Authenticity, voice fidelity, persona learning">
          <AuthenticityPanel project={project} busy={busy} dirty={dirty || editing} onStarted={onTweakStarted} />
          <FidelityPanel project={project} />
          <EvolutionCard project={project} />
        </RailGroup>
        <RailGroup id="brief" title="Brief & settings" hint="What this post was written from">
          <BriefCard project={project} onEdit={onOpenSettings} disabled={busy} />
          <DialsSummary project={project} onEdit={onOpenSettings} disabled={busy} />
        </RailGroup>
      </aside>

      {/* Phone and tablet: the main actions stay one tap away while scrolling a long post. */}
      <div className="fixed inset-x-0 bottom-0 z-20 flex items-center gap-2 border-t border-line bg-surface px-4 py-2 lg:hidden">
        {mode === 'markdown' && (
          <Button size="sm" icon={<Save className="size-4" />} disabled={!dirty || busy} loading={update.isPending} onClick={save} className="flex-1">
            Save
          </Button>
        )}
        <Button size="sm" variant="flame" icon={<FileDown className="size-4" />} onClick={() => setExportOpen(true)} disabled={dirty} className="flex-1">
          Export
        </Button>
        <Button size="sm" variant="secondary" icon={<PencilLine className="size-4" />} onClick={onOpenSettings} disabled={busy} className="flex-1">
          Settings
        </Button>
      </div>

      <ExportDialog
        projectId={project.id}
        open={exportOpen}
        onClose={() => setExportOpen(false)}
        initial={String((project.resolved_dials as Record<string, unknown>)?.platform ?? 'medium')}
        missingAlt={project.images.filter((i) => i.url && !i.alt.trim()).map((i) => i.kind_label || i.slot_id)}
        onSync={() => {
          setExportOpen(false)
          setSyncOpen(true)
        }}
      />
      <PublishedSyncDialog project={project} open={syncOpen} onClose={() => setSyncOpen(false)} />
    </div>
  )
}

export function ProjectPage() {
  const id = Number(useParams().id)
  const [params, setParams] = useSearchParams()
  const qc = useQueryClient()
  const { data: project, isLoading, error } = useProject(id)
  const { data: allPersonas } = usePersonas()
  const { generate, interview } = useProjectMutations(id)
  const { start: startAB } = useABTestMutations(id, undefined)
  const [settingsOpen, setSettingsOpen] = useState(false)
  // The last finished job, kept after the URL is cleared so its outcome can be shown.
  const [finished, setFinished] = useState<{ kind: string; state: JobState } | null>(null)
  const jobId = params.get('job') ?? project?.active_job_id ?? null
  const jobKind = params.get('kind') ?? project?.active_job_kind ?? 'generate_post'

  const job = useJob(jobId, (state) => {
    void qc.invalidateQueries({ queryKey: keys.project(id) })
    void qc.invalidateQueries({ queryKey: keys.projects })
    // An A/B job changes its test: the choice, the reveal, the parts taken.
    void qc.invalidateQueries({ queryKey: ['ab-tests'] })
    setFinished({ kind: jobKind, state })
    setParams({}, { replace: true })
  })

  if (isLoading) return <Spinner />
  if (error || !project) return <Notice tone="error">{error ? errorText(error) : 'Post not found.'}</Notice>

  const running = !!jobId && job.status !== 'succeeded' && job.status !== 'failed'
  // Only a full generation takes over the page; other text jobs (feedback, references) show a banner over the editor.
  const generating = running && jobKind === 'generate_post'
  // An A/B test takes over the page until a winner is picked: two posts being written, then the blind choice.
  const abWriting = running && jobKind === 'ab_generate'
  const abDeciding = running && jobKind === 'ab_decide'
  const abTest = project.ab_test
  const abOpen = !!abTest && ['voting', 'error', 'generating', 'deciding'].includes(abTest.status)
  // Everything else that changes the post works under a banner, with a Stop button.
  const working = running && !generating && !abWriting
  const follow = (j: JobOut) => {
    setFinished(null)
    setParams({ job: j.id, kind: j.kind }, { replace: true })
  }
  const regenerate = () => generate.mutate(undefined, { onSuccess: follow })
  const runABTest = () => startAB.mutate(undefined, { onSuccess: follow })
  const askQuestions = () => interview.mutate(undefined, { onSuccess: follow })
  const stopped = finished && isStopped(finished.state) ? finished : null
  const failed = finished?.state.status === 'failed' && !stopped ? finished : null

  let banner: ReactNode = null
  if (working) {
    banner = (
      <Card className="space-y-2">
        <div className="flex items-center justify-between gap-3">
          <p className="text-sm font-semibold">{RUNNING_TITLE[jobKind] ?? 'Working on your post…'}</p>
          {jobId && <StopButton key={jobId} jobId={jobId} title="Stop this. Your post stays as it is." />}
        </div>
        <ProgressBar value={job.progress} label={PROGRESS_LABEL[jobKind] ?? 'Progress'} />
        <p className="text-xs text-muted">{job.message || 'Starting'}</p>
      </Card>
    )
  } else if (stopped) {
    const left = project.images.filter((i) => i.status === 'error' && i.error?.startsWith('Stopped before')).length
    banner = (
      <Notice title="Stopped">
        {stopped.kind === 'generate_post' && left > 0
          ? `The text is finished; ${left} image${left === 1 ? ' is' : 's are'} still to draw (use Redraw on ${left === 1 ? 'it' : 'each'}).`
          : stopped.kind === 'generate_post'
            ? project.markdown
              ? 'Your post is whole and ready to edit.'
              : 'Nothing was written yet. Start again whenever you like.'
            : 'Anything it had already finished was kept.'}{' '}
        {project.revisions.length > 0 && 'Undo steps back through the changes to your post.'}
      </Notice>
    )
  } else if (finished?.kind === 'ab_decide' && finished.state.status === 'succeeded' && finished.state.result?.notes_error) {
    banner = (
      <Notice tone="warn" title="Your blend note could not be applied">
        {String(finished.state.result.notes_error)} Try it again with “Tweak with feedback”.
      </Notice>
    )
  } else if (finished?.kind === 'interview' && finished.state.status === 'succeeded' && project.markdown) {
    banner = (
      <Notice tone="success" title="Your questions are ready">
        Open “Edit brief &amp; settings” to answer them, then regenerate the post.
      </Notice>
    )
  } else if (finished?.kind === 'humanize_post' && finished.state.status === 'succeeded') {
    banner = <HumanizeResult result={finished.state.result ?? {}} />
  } else if (finished?.kind === 'enrich_post' && finished.state.status === 'succeeded') {
    const added = Number(finished.state.result?.added ?? 0)
    banner = (
      <Notice tone="success" title={`Added ${added} reference${added === 1 ? '' : 's'}`}>
        Each one is marked next to its link in the post. Not quite right? Redraw it, or use “Undo last change”.
      </Notice>
    )
  } else if (finished?.kind === 'add_image' && finished.state.status === 'succeeded') {
    const result = finished.state.result ?? {}
    banner = (
      <Notice tone={result.image_error ? 'warn' : 'success'} title="Image added">
        {String(result.summary ?? 'Done.')}
        {result.image_error ? ` The image itself could not be drawn (${String(result.image_error)}); use Redraw on it.` : ''} Not quite right? Use “Undo last
        change”; it takes the image out too.
      </Notice>
    )
  } else if (finished?.kind === 'tweak_post' && finished.state.status === 'succeeded') {
    const result = finished.state.result ?? {}
    const skipped = (result.skipped as string[] | undefined) ?? []
    banner = (
      <Notice tone="success" title="Feedback applied">
        {String(result.summary ?? 'Done.')}
        {skipped.length > 0 && ` ${skipped.length} edit${skipped.length > 1 ? 's' : ''} could not be placed; try quoting the sentence you mean.`} Not quite
        right? Use “Undo last change”.
      </Notice>
    )
  }

  return (
    <>
      <div className="mb-6 flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0">
          {project.series ? (
            <p className="text-sm font-semibold text-muted">
              <Link to={`/series/${project.series.id}`} className="hover:underline">
                {project.series.title}
              </Link>{' '}
              · Part {project.series.position} of {project.series.count}
            </p>
          ) : (
            <p className="text-sm font-semibold text-muted">Post</p>
          )}
          <h1 className="text-2xl font-bold tracking-tight sm:text-3xl">{project.title || 'Untitled post'}</h1>
        </div>
        {abWriting || abOpen ? (
          <Badge tone="accent">A/B test</Badge>
        ) : generating || project.status === 'generating' ? (
          <Badge tone="accent">Writing…</Badge>
        ) : project.status === 'error' ? (
          <Badge tone="danger">Needs attention</Badge>
        ) : project.markdown ? (
          <StageControl project={project} disabled={running} />
        ) : null}
      </div>
      {allPersonas?.find((p) => p.id === project.persona_id)?.is_example && (
        <div className="mb-6">
          <Notice title="This is an example post">
            It was built offline to show what Inferno Ghostwriter produces: the illustrations are placeholders and no Claude call was made. Set up your own
            persona to write in your voice, then remove the example from the Personas page.
          </Notice>
        </div>
      )}
      {failed && (
        <div className="mb-6">
          <Notice tone="error" title={FAILED_TITLE[failed.kind] ?? 'Generation stopped'}>
            {failed.state.error}
          </Notice>
        </div>
      )}
      {project.status === 'error' && !generating && !failed && project.error && (
        <div className="mb-6">
          <Notice tone="error" title="The last generation failed">
            {project.error}
          </Notice>
        </div>
      )}
      {generating ? (
        <GenerationView job={job} projectId={id} jobId={jobId} />
      ) : abWriting ? (
        <ABGenerationView job={job} jobId={jobId} />
      ) : abDeciding && !project.markdown ? (
        banner
      ) : abOpen && abTest && !abDeciding ? (
        <ABCompare projectId={project.id} testId={abTest.id} onStarted={follow} />
      ) : working && !project.markdown ? (
        banner
      ) : !project.markdown && (project.interview ?? []).length > 0 && project.status !== 'generating' ? (
        <InterviewCard key={(project.interview ?? []).map((q) => q.question).join('|')} project={project} onStarted={follow} />
      ) : project.markdown ? (
        <Editor
          project={project}
          banner={
            <>
              {abTest?.status === 'decided' && !abDeciding && <ABReveal projectId={project.id} testId={abTest.id} />}
              {banner}
            </>
          }
          busy={working}
          onRegenerate={regenerate}
          onABTest={runABTest}
          onOpenSettings={() => setSettingsOpen(true)}
          onTweakStarted={follow}
        />
      ) : (
        <Card className="space-y-4">
          {stopped && banner}
          {project.series && (
            <p className="text-sm">
              A planned part of{' '}
              <Link to={`/series/${project.series.id}`} className="font-semibold text-accent hover:underline">
                {project.series.title}
              </Link>
              : it is written knowing what the other parts cover. Edit its plan on the series page.
            </p>
          )}
          <p className="whitespace-pre-wrap text-muted">{project.prompt}</p>
          {(generate.error || startAB.error || interview.error) && (
            <Notice tone="error">{errorText(generate.error ?? startAB.error ?? interview.error)}</Notice>
          )}
          <div className="flex flex-wrap gap-2">
            <Button variant="flame" onClick={regenerate} loading={generate.isPending}>
              Write this post
            </Button>
            <Button variant="secondary" onClick={askQuestions} loading={interview.isPending}>
              Interview me first
            </Button>
            <Button variant="secondary" onClick={runABTest} loading={startAB.isPending}>
              Write two versions (A/B test)
            </Button>
            <Button variant="secondary" onClick={() => setSettingsOpen(true)}>
              Edit brief & settings
            </Button>
          </div>
        </Card>
      )}
      <PostSettingsDialog
        project={project}
        open={settingsOpen}
        onClose={() => setSettingsOpen(false)}
        onStarted={(j) => {
          setSettingsOpen(false)
          follow(j)
        }}
      />
    </>
  )
}
