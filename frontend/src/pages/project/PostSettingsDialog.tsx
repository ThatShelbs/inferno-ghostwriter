import { ChevronDown, ListTree, RefreshCw, RotateCcw, Undo2 } from 'lucide-react'
import { useState } from 'react'

import { errorText } from '../../api/client'
import { usePersonas, useABTestMutations, useProjectMutations } from '../../api/hooks'
import type { InterviewAnswer, JobOut, ProjectOut } from '../../api/types.gen'
import { DialsFields } from '../../components/DialsFields'
import { FormulaFields } from '../../components/FormulaFields'
import { OpeningFields } from '../../components/OpeningFields'
import { SourcesField } from '../../components/SourcesField'
import { Button, Dialog, Field, Notice, Select, Textarea } from '../../components/ui'
import { planOutline } from '../../lib/outline'
import { fromProject, toSourceIn, type SourceDraft } from '../../lib/sources'
import { InterviewFields } from './InterviewCard'
import { PLATFORMS, buildDials, dialsToState, emptyDials, shownDials, type DialsState, type Platform } from '../dials'

/** Edit the brief, persona and settings that wrote this post, then regenerate it. Nothing is saved until then. */
export function PostSettingsDialog({
  project,
  open,
  onClose,
  onStarted,
}: {
  project: ProjectOut
  open: boolean
  onClose: () => void
  onStarted: (job: JobOut) => void
}) {
  return (
    <Dialog open={open} onClose={onClose} title="Brief & settings" wide>
      {/* Mounted only while open, so every opening starts from the post's saved brief and settings. */}
      {open && <SettingsForm project={project} onStarted={onStarted} />}
    </Dialog>
  )
}

function SettingsForm({ project, onStarted }: { project: ProjectOut; onStarted: (job: JobOut) => void }) {
  const { generate, interview } = useProjectMutations(project.id)
  const { start: startAB } = useABTestMutations(project.id)
  const { data: personas = [] } = usePersonas()
  const [prompt, setPrompt] = useState(project.prompt)
  const [personaId, setPersonaId] = useState(project.persona_id)
  const [dials, setDials] = useState<DialsState>(() => dialsToState(project.dials))
  const [showPlan, setShowPlan] = useState(false)
  const [answers, setAnswers] = useState<InterviewAnswer[]>(project.interview ?? [])
  const [sources, setSources] = useState<SourceDraft[]>(() => fromProject(project.sources))
  const set = (patch: Partial<DialsState>) => setDials((d) => ({ ...d, ...patch }))

  const persona = personas.find((p) => p.id === personaId)
  const writable = personas.filter((p) => p.voice_profile_version || p.id === project.persona_id)
  const platform = dials.platform ?? (persona?.default_platform as Platform | undefined) ?? 'medium'
  const outline = planOutline(project.plan)
  const changedDials = Object.keys(buildDials(dials)).length > 0
  // A source that is still being checked, or that was found unreadable, holds the rewrite back until it is fixed or removed.
  const sourcesOk = !sources.some((s) => s.check === 'checking') && !sources.some((s) => s.check === 'error')
  const canWrite = prompt.trim().length >= 3 && !!persona?.voice_profile_version && sourcesOk

  const body = () => {
    // revision_passes is not on the form; keep it if the post had one.
    const passes = project.dials?.revision_passes
    return {
      prompt: prompt.trim(),
      persona_id: personaId,
      dials: { ...buildDials(dials), ...(passes !== undefined ? { revision_passes: Number(passes) } : {}) },
      ...(answers.length ? { interview: answers } : {}),
      // Sent whenever the post has or had sources, so removing the last one clears it; an unchanged one keeps what was read.
      ...(sources.length || project.sources?.length ? { sources: sources.map(toSourceIn) } : {}),
    }
  }
  const submit = () => generate.mutate(body(), { onSuccess: onStarted })

  return (
    <form
      className="space-y-5"
      onSubmit={(e) => {
        e.preventDefault()
        submit()
      }}
    >
      <div className="grid gap-6 md:grid-cols-[minmax(0,1fr)_16rem]">
        <div className="min-w-0 space-y-4">
          <Field label="Brief or outline" hint="What this post was written from. Refine it, add bullets, or paste a new outline." htmlFor="settings-prompt">
            <Textarea id="settings-prompt" rows={12} value={prompt} onChange={(e) => setPrompt(e.target.value)} required minLength={3} />
          </Field>
          {prompt !== project.prompt && (
            <Button type="button" size="sm" variant="ghost" icon={<Undo2 className="size-4" />} onClick={() => setPrompt(project.prompt)}>
              Revert to original brief
            </Button>
          )}
          <div className="space-y-3 rounded-lg border border-line p-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <h3 className="font-bold">Interview (optional)</h3>
                <p className="text-sm text-muted">
                  {answers.length ? 'Your answers are worked into the post close to your own words.' : 'Have Claude ask you 3-5 questions about this post.'}
                </p>
              </div>
              <Button
                type="button"
                size="sm"
                variant="secondary"
                loading={interview.isPending}
                onClick={() => interview.mutate(undefined, { onSuccess: onStarted })}
              >
                {answers.length ? 'Ask new questions' : 'Interview me'}
              </Button>
            </div>
            {answers.length > 0 && <InterviewFields answers={answers} onChange={setAnswers} idPrefix="settings-" />}
            {interview.error && <Notice tone="error">{errorText(interview.error)}</Notice>}
          </div>
          <div className="space-y-3 rounded-lg border border-line p-3">
            <div>
              <h3 className="font-bold">Sources (optional)</h3>
              <p className="text-sm text-muted">
                What the post is about: a repo, a folder, a page or tweet, pasted text, or a screenshot. They are read again each time you regenerate.
              </p>
            </div>
            <SourcesField sources={sources} setSources={setSources} idPrefix="settings-" />
          </div>
          {outline && (
            <div className="rounded-lg border border-line">
              <button
                type="button"
                className="flex w-full items-center justify-between px-3 py-2 text-sm font-semibold"
                aria-expanded={showPlan}
                onClick={() => setShowPlan((v) => !v)}
              >
                Outline Claude planned
                <ChevronDown className={`size-4 transition ${showPlan ? 'rotate-180' : ''}`} aria-hidden />
              </button>
              {showPlan && (
                <div className="space-y-2 border-t border-line p-3">
                  <pre className="max-h-56 overflow-auto text-xs whitespace-pre-wrap text-muted">{outline}</pre>
                  <Button type="button" size="sm" variant="secondary" icon={<ListTree className="size-4" />} onClick={() => setPrompt(outline)}>
                    Use as my outline
                  </Button>
                </div>
              )}
            </div>
          )}
        </div>

        <div className="space-y-5">
          <Field label="Persona" htmlFor="settings-persona">
            <Select id="settings-persona" value={personaId} onChange={(e) => setPersonaId(Number(e.target.value))}>
              {writable.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.name}
                  {p.voice_profile_version ? '' : ' (no voice profile)'}
                </option>
              ))}
            </Select>
          </Field>
          <Field label="Publishing on" htmlFor="settings-platform">
            <Select id="settings-platform" value={platform} onChange={(e) => set({ platform: e.target.value as Platform })}>
              {PLATFORMS.map(([value, label]) => (
                <option key={value} value={value}>
                  {label}
                </option>
              ))}
            </Select>
          </Field>
          <div className="space-y-3 border-t border-line pt-4">
            <h3 className="font-bold">Formula</h3>
            <FormulaFields
              value={dials.formula}
              onChange={(patch) => set({ formula: { ...dials.formula, ...patch } })}
              defaults={persona?.default_formula}
              brief={prompt}
              humor={shownDials(dials, persona).humor}
              idPrefix="settings-"
            />
          </div>
          <div className="space-y-3 border-t border-line pt-4">
            <h3 className="font-bold">Opening image</h3>
            <OpeningFields
              style={dials.openingStyle}
              note={dials.openingNote}
              onChange={set}
              defaultStyle={persona?.default_opening_style}
              formula={dials.formula}
              formulaDefaults={persona?.default_formula}
              brief={prompt}
              humor={shownDials(dials, persona).humor}
              idPrefix="settings-"
            />
          </div>
          <div className="border-t border-line pt-4">
            <DialsFields dials={dials} onChange={set} persona={persona} idPrefix="settings-" />
          </div>
          <Button type="button" variant="ghost" size="sm" icon={<RotateCcw className="size-4" />} disabled={!changedDials} onClick={() => setDials(emptyDials)}>
            Reset to persona defaults
          </Button>
        </div>
      </div>

      {persona && !persona.voice_profile_version && (
        <Notice tone="warn">{persona.name} has no voice profile yet. Pick another persona or generate one first.</Notice>
      )}
      {(generate.error || startAB.error) && <Notice tone="error">{errorText(generate.error ?? startAB.error)}</Notice>}
      <div className="flex flex-wrap items-center justify-between gap-3 border-t border-line pt-4">
        <p className="text-sm text-muted">Regenerating replaces the current text and images. Pinned titles are kept.</p>
        <div className="flex flex-wrap gap-2">
          <Button
            type="button"
            variant="secondary"
            disabled={!canWrite}
            loading={startAB.isPending}
            onClick={() => startAB.mutate(body(), { onSuccess: onStarted })}
          >
            A/B test these settings
          </Button>
          <Button type="submit" variant="flame" icon={<RefreshCw className="size-4" />} disabled={!canWrite} loading={generate.isPending}>
            Regenerate with these settings
          </Button>
        </div>
      </div>
    </form>
  )
}
