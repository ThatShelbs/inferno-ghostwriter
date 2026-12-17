import { Check, Copy, FileText, Pencil, Trash2, X } from 'lucide-react'
import { useState } from 'react'
import { useNavigate, useParams, useSearchParams } from 'react-router'

import { errorText } from '../api/client'
import { useOpeningStyles, usePersona, usePersonaMutations, useSampleMutations, useSamples } from '../api/hooks'
import type { PersonaOut, PersonaUpdate } from '../api/types.gen'
import { EvolutionPanel } from '../components/EvolutionPanel'
import { FormulaFields } from '../components/FormulaFields'
import { SampleUploader } from '../components/SampleUploader'
import { VoiceProfilePanel } from '../components/VoiceProfilePanel'
import { VoiceStart } from '../components/VoiceStart'
import { Badge, Button, Card, Dialog, Field, Input, Notice, PageHeader, Select, Slider, Spinner, Switch, Textarea } from '../components/ui'
import { VoiceChips } from '../components/VoicePicker'
import { Tabs } from '../components/tabs'
import { panelDomId, tabDomId } from '../lib/tabs'
import { buildFormula, formulaFrom } from '../lib/formula'
import { autoReferenceCount } from '../lib/references'
import { InsightsTab } from './persona/InsightsTab'
import { PLATFORMS, STYLE_DIALS, autoImageCount, styleLabel, type Education, type HandsOnCharts, type IncludeCode, type Platform } from './dials'

type Tab = 'samples' | 'voice' | 'insights' | 'evolution' | 'settings'
const TABS: Tab[] = ['samples', 'voice', 'insights', 'evolution', 'settings']

function SamplesTab({ personaId }: { personaId: number }) {
  const { data: samples, isLoading } = useSamples(personaId)
  const mutations = useSampleMutations(personaId)
  const { data: persona } = usePersona(personaId)
  const navigate = useNavigate()
  return (
    <div className="space-y-6">
      {persona && persona.own_samples === 0 && (
        <Card className="space-y-3">
          <div>
            <h2 className="text-lg font-bold">No posts of your own yet? Start from a voice</h2>
            <p className="text-sm text-muted">
              Pick a ready-made voice, name writers you admire, or answer a few questions. Add your own posts below at any time and the voice gets more like
              you.
            </p>
          </div>
          <VoiceStart persona={persona} onChosen={() => navigate('?tab=voice')} />
        </Card>
      )}
      <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.1fr)]">
        <Card>
          <h2 className="mb-4 text-lg font-bold">Add writing samples</h2>
          <SampleUploader personaId={personaId} />
        </Card>
        <div className="min-w-0 space-y-3">
          <h2 className="text-lg font-bold">Samples ({samples?.length ?? 0})</h2>
          {isLoading && <Spinner />}
          {samples?.length === 0 && <p className="text-muted">No samples yet.</p>}
          <ul className="space-y-2">
            {samples?.map((sample) => (
              <li key={sample.id} className="flex items-start gap-3 rounded-xl border border-line bg-surface p-3">
                <FileText className="mt-0.5 size-5 shrink-0 text-accent" aria-hidden />
                <div className="min-w-0 flex-1">
                  <p className="truncate font-semibold" title={sample.title}>
                    {sample.title}
                  </p>
                  <div className="mt-1 flex flex-wrap items-center justify-between gap-2">
                    <p className="flex flex-wrap gap-x-1.5 text-xs text-muted">
                      <span>{sample.word_count.toLocaleString()} words</span>
                      <span aria-hidden>·</span>
                      <span>
                        {sample.image_count} image{sample.image_count === 1 ? '' : 's'}
                      </span>
                      <span aria-hidden>·</span>
                      <span className="uppercase">{sample.source_type}</span>
                      {sample.analyzed && (
                        <>
                          <span aria-hidden>·</span>
                          <span className="text-success">analyzed</span>
                        </>
                      )}
                    </p>
                    <div className="flex shrink-0 items-center gap-1">
                      <Select
                        aria-label={`Sample type for ${sample.title}`}
                        className="h-8 w-32 text-xs"
                        value={sample.kind}
                        onChange={(e) => mutations.setKind.mutate({ id: sample.id, kind: e.target.value as 'own' | 'influence' })}
                      >
                        <option value="own">My writing</option>
                        <option value="influence">Influence</option>
                      </Select>
                      <button
                        type="button"
                        className="rounded-md p-1.5 text-muted hover:bg-danger-soft hover:text-danger"
                        aria-label={`Delete ${sample.title}`}
                        onClick={() => mutations.remove.mutate(sample.id)}
                      >
                        <Trash2 className="size-4" />
                      </button>
                    </div>
                  </div>
                </div>
              </li>
            ))}
          </ul>
        </div>
      </div>
    </div>
  )
}

function defaultsFrom(persona: PersonaOut) {
  return {
    name: persona.name,
    display_name: persona.display_name,
    visual_style: persona.visual_style,
    credit_template: persona.credit_template,
    image_quality: (persona.image_quality ?? '') as NonNullable<PersonaUpdate['image_quality']>,
    default_humor: persona.default_humor,
    default_education: persona.default_education as Education,
    default_target_words: persona.default_target_words,
    default_image_count: persona.default_image_count ?? 0,
    // null = automatic (about one per 150 words), 0 = none
    default_reference_count: persona.default_reference_count,
    favorite_voices: persona.favorite_voices ?? [],
    blocked_voices: persona.blocked_voices ?? [],
    own_sites: persona.own_sites ?? [],
    amazon_affiliate_tag: persona.amazon_affiliate_tag ?? '',
    default_storytelling: persona.default_storytelling,
    default_opinion: persona.default_opinion,
    default_formality: persona.default_formality,
    default_technical_depth: persona.default_technical_depth,
    default_skimmability: persona.default_skimmability,
    default_include_code: persona.default_include_code as IncludeCode,
    default_hands_on_charts: persona.default_hands_on_charts as HandsOnCharts,
    default_platform: persona.default_platform as Platform,
    default_formula: buildFormula(formulaFrom(persona.default_formula)),
    default_opening_style: persona.default_opening_style,
    default_interview: persona.default_interview,
    voice_profile_words: persona.voice_profile_words,
    voice_sample_max_words: persona.voice_sample_max_words,
    voice_sample_min_words: persona.voice_sample_min_words,
    voice_influence_weight: persona.voice_influence_weight,
  } satisfies PersonaUpdate
}

const INFLUENCE_LABELS = ['Ignore influences', 'A light touch', 'Borrow what fits', 'Lean on them', 'A major source']

function influenceLabel(value: number) {
  if (value === 0) return INFLUENCE_LABELS[0]
  if (value <= 3) return `${value}/10 · ${INFLUENCE_LABELS[1]}`
  if (value <= 6) return `${value}/10 · ${INFLUENCE_LABELS[2]}`
  if (value <= 9) return `${value}/10 · ${INFLUENCE_LABELS[3]}`
  return `${value}/10 · ${INFLUENCE_LABELS[4]}`
}

function lessonText(lesson: PersonaOut['edit_lessons'][number]) {
  if (lesson.kind === 'remove') return <>You cut &ldquo;{lesson.old}&rdquo;</>
  if (lesson.kind === 'replace')
    return (
      <>
        You changed &ldquo;{lesson.old}&rdquo; to &ldquo;{lesson.new}&rdquo;
      </>
    )
  return <>You asked: &ldquo;{lesson.old}&rdquo;</>
}

function LessonsCard({ persona }: { persona: PersonaOut }) {
  const { forgetLessons } = usePersonaMutations()
  const lessons = persona.edit_lessons
  return (
    <Card className="h-fit space-y-4">
      <div className="flex items-start justify-between gap-3">
        <div>
          <h2 className="text-lg font-bold">Learned from your edits</h2>
          <p className="text-sm text-muted">
            When you edit a post or give feedback, Inferno Ghostwriter remembers what you change and writes so you won&rsquo;t have to change it again. It also
            feeds the next voice profile.
          </p>
        </div>
        {lessons.length > 0 && (
          <Button size="sm" variant="ghost" onClick={() => confirm('Forget everything learned from your edits?') && forgetLessons.mutate({ id: persona.id })}>
            Forget all
          </Button>
        )}
      </div>
      {lessons.length === 0 ? (
        <p className="text-sm text-muted">Nothing yet. Edit a generated post and save it, or tweak one with feedback.</p>
      ) : (
        <ul className="space-y-2">
          {lessons.map((lesson, index) => (
            <li key={`${lesson.kind}-${lesson.old}-${lesson.new}`} className="flex items-start gap-3 rounded-xl border border-line p-3 text-sm">
              <p className="min-w-0 flex-1 break-words">
                {lessonText(lesson)}
                {(lesson.count ?? 1) > 1 && <span className="text-muted"> · {lesson.count} times</span>}
              </p>
              <button
                type="button"
                className="rounded-md p-1 text-muted hover:bg-danger-soft hover:text-danger"
                aria-label="Forget this edit"
                onClick={() => forgetLessons.mutate({ id: persona.id, index })}
              >
                <X className="size-4" />
              </button>
            </li>
          ))}
        </ul>
      )}
    </Card>
  )
}

function SettingsTab({ persona }: { persona: PersonaOut }) {
  const { update, remove } = usePersonaMutations()
  const { data: openingCatalog } = useOpeningStyles()
  const navigate = useNavigate()
  const [draft, setDraft] = useState(() => defaultsFrom(persona))
  const set = (patch: Partial<typeof draft>) => setDraft((d) => ({ ...d, ...patch }))
  const dirty = JSON.stringify(draft) !== JSON.stringify(defaultsFrom(persona))

  return (
    <div className="grid gap-6 xl:grid-cols-2">
      <Card className="h-fit space-y-5">
        <h2 className="text-lg font-bold">Identity and images</h2>
        <Field label="Persona name" htmlFor="p-name">
          <Input id="p-name" value={draft.name} maxLength={80} onChange={(e) => set({ name: e.target.value })} />
        </Field>
        <Field label="Byline for image credits" htmlFor="p-byline">
          <Input id="p-byline" value={draft.display_name} onChange={(e) => set({ display_name: e.target.value })} />
        </Field>
        <Field
          label="Image credit format"
          hint="{name} is the byline, {tool} is the Claude model that drew the image. Example: Author: {name}; Made with {tool}"
          htmlFor="p-credit"
        >
          <Input id="p-credit" value={draft.credit_template} onChange={(e) => set({ credit_template: e.target.value })} />
        </Field>
        <Field label="Visual style for generated images" hint="Filled in from your voice profile. Keeps a post's images looking like a set." htmlFor="p-visual">
          <Input id="p-visual" value={draft.visual_style} onChange={(e) => set({ visual_style: e.target.value })} />
        </Field>
        <Field
          label="Image quality"
          hint="Lean draws a couple of candidates per image; Max draws more and refines every finalist (several times the model calls). Overrides Settings for this persona's posts."
          htmlFor="p-image-quality"
        >
          <Select
            id="p-image-quality"
            value={draft.image_quality}
            onChange={(e) => set({ image_quality: e.target.value as NonNullable<PersonaUpdate['image_quality']> })}
          >
            <option value="">Use the app setting</option>
            <option value="lean">Lean (fewer model calls)</option>
            <option value="max">Max (more candidates, more calls)</option>
          </Select>
        </Field>
        <div className="flex items-center justify-between gap-4 rounded-xl border border-line p-4">
          <div>
            <p className="font-semibold">Web research on best practices</p>
            <p className="text-sm text-muted">
              When generating the voice profile, research current advice on titles, storytelling, skimmable structure, humor and credibility.
            </p>
          </div>
          <Switch
            checked={persona.research_enabled}
            label="Web research"
            onChange={(value) => update.mutate({ id: persona.id, body: { research_enabled: value } })}
          />
        </div>
      </Card>

      <Card className="h-fit space-y-5">
        <div>
          <h2 className="text-lg font-bold">Defaults for new posts</h2>
          <p className="text-sm text-muted">
            Every post starts here; you can still change any of them per post. Style dials at 5 mean &ldquo;as I write&rdquo;.
          </p>
        </div>
        <Slider
          label="Target length"
          min={500}
          max={5000}
          step={100}
          value={draft.default_target_words}
          onChange={(v) => set({ default_target_words: v })}
          format={(v) => `${v.toLocaleString()} words`}
        />
        <Slider
          label="Images per post"
          min={0}
          max={22}
          value={draft.default_image_count}
          onChange={(v) => set({ default_image_count: v === 1 ? 2 : v })}
          format={(v) => (v === 0 ? `Automatic (~${autoImageCount(draft.default_target_words)})` : `${v} images`)}
        />
        <Slider
          label="References per post"
          min={-1}
          max={30}
          value={draft.default_reference_count ?? -1}
          onChange={(v) => set({ default_reference_count: v < 0 ? null : v })}
          format={(v) => (v < 0 ? `Automatic (~${autoReferenceCount(draft.default_target_words)})` : v === 0 ? 'None' : `${v} references`)}
        />
        {draft.default_reference_count !== 0 && (
          <div className="grid gap-4 sm:grid-cols-2">
            <VoiceChips
              id="p-favorite-voices"
              label="Voices you like to quote"
              hint="Offered first for quotes and social posts in every post. Each quote is still checked on the web."
              names={draft.favorite_voices}
              onChange={(names) => set({ favorite_voices: names })}
            />
            <VoiceChips
              id="p-blocked-voices"
              label="Never quote"
              hint="Left out of every post. People quoted in your last few posts are rested automatically."
              names={draft.blocked_voices}
              onChange={(names) => set({ blocked_voices: names })}
            />
            <Field
              label="Your blog or profile pages"
              hint="One address per line, e.g. your Medium profile or Substack. Posts usually link one of your earlier posts found there (writing samples you imported by URL count too)."
              htmlFor="p-own-sites"
            >
              <Textarea
                id="p-own-sites"
                rows={3}
                value={draft.own_sites.join('\n')}
                placeholder="https://medium.com/@you"
                onChange={(e) => set({ own_sites: e.target.value.split('\n').slice(0, 10) })}
              />
            </Field>
            <Field
              label="Amazon Associates tag (optional)"
              hint="Book links go to the publisher's page first. Amazon links get your tag and say (affiliate link); every other book link says (non-affiliate link)."
              htmlFor="p-affiliate-tag"
            >
              <Input
                id="p-affiliate-tag"
                value={draft.amazon_affiliate_tag}
                maxLength={40}
                placeholder="yourname-20"
                onChange={(e) => set({ amazon_affiliate_tag: e.target.value })}
              />
            </Field>
          </div>
        )}
        <Slider label="Humor" min={0} max={10} value={draft.default_humor} onChange={(v) => set({ default_humor: v })} format={(v) => `${v}/10`} />
        {STYLE_DIALS.map(({ key, label, low, high }) => (
          <Slider
            key={key}
            label={label}
            min={0}
            max={10}
            value={draft[`default_${key}`]}
            onChange={(v) => set({ [`default_${key}`]: v })}
            format={(v) => styleLabel(v, low, high)}
          />
        ))}
        <div className="grid gap-4 sm:grid-cols-3">
          <Field label="Education level" htmlFor="p-edu">
            <Select id="p-edu" value={draft.default_education} onChange={(e) => set({ default_education: e.target.value as Education })}>
              <option value="beginner">Beginner</option>
              <option value="intermediate">Intermediate</option>
              <option value="expert">Expert</option>
            </Select>
          </Field>
          <Field label="Code snippets" htmlFor="p-code">
            <Select id="p-code" value={draft.default_include_code} onChange={(e) => set({ default_include_code: e.target.value as IncludeCode })}>
              <option value="auto">Where they help</option>
              <option value="yes">Include them</option>
              <option value="no">No code</option>
            </Select>
          </Field>
          <Field label="Real-data or Illustrative charts" htmlFor="p-handson" hint="For new drafts only.">
            <Select id="p-handson" value={draft.default_hands_on_charts} onChange={(e) => set({ default_hands_on_charts: e.target.value as HandsOnCharts })}>
              <option value="auto">Automatic</option>
              <option value="lots">Real-data charts</option>
              <option value="few">A few Real-data charts, the rest Illustrative</option>
              <option value="none">Illustrative charts only</option>
            </Select>
          </Field>
          <Field label="Platform" htmlFor="p-platform">
            <Select id="p-platform" value={draft.default_platform} onChange={(e) => set({ default_platform: e.target.value as Platform })}>
              {PLATFORMS.map(([value, label]) => (
                <option key={value} value={value}>
                  {label.split(' (')[0]}
                </option>
              ))}
            </Select>
          </Field>
        </div>
      </Card>

      <Card className="h-fit space-y-5">
        <div>
          <h2 className="text-lg font-bold">Default formula</h2>
          <p className="text-sm text-muted">
            The shape new posts start from: article type, opener, body and closer. Leave a part automatic to write it the way your voice profile describes. You
            can still change it per post.
          </p>
        </div>
        <FormulaFields
          value={draft.default_formula}
          onChange={(patch) => set({ default_formula: buildFormula({ ...draft.default_formula, ...patch }) })}
          humor={draft.default_humor}
          idPrefix="p-"
        />
        <div className="space-y-3 border-t border-line pt-4">
          <div>
            <h3 className="font-bold">Opening image</h3>
            <p className="text-sm text-muted">How new posts open. Auto lets the panel pick the most clickable idea for each post.</p>
          </div>
          <Field label="Style" htmlFor="p-opening">
            <Select id="p-opening" value={draft.default_opening_style} onChange={(e) => set({ default_opening_style: e.target.value })}>
              <option value="auto">Auto: the panel picks</option>
              {openingCatalog.styles.map((s) => (
                <option key={s.id} value={s.id}>
                  {s.label}
                </option>
              ))}
            </Select>
          </Field>
        </div>
        <div className="flex items-center justify-between gap-4 border-t border-line pt-4">
          <div>
            <h3 className="font-bold">Interview me first</h3>
            <p className="text-sm text-muted">Start new posts with 3-5 questions about your stories and opinions. You can still skip them.</p>
          </div>
          <Switch checked={!!draft.default_interview} label="Interview me first" onChange={(value) => set({ default_interview: value })} />
        </div>
      </Card>

      <Card className="h-fit space-y-5">
        <div>
          <h2 className="text-lg font-bold">Voice profile settings</h2>
          <p className="text-sm text-muted">Used the next time you generate the voice profile.</p>
        </div>
        <Slider
          label="Voice profile length"
          min={500}
          max={6000}
          step={250}
          value={draft.voice_profile_words}
          onChange={(v) => set({ voice_profile_words: v })}
          format={(v) => `About ${v.toLocaleString()} words`}
        />
        <Slider
          label="Words read from each sample"
          min={0}
          max={10000}
          step={500}
          value={draft.voice_sample_max_words}
          onChange={(v) => set({ voice_sample_max_words: v })}
          format={(v) => (v === 0 ? 'The whole sample' : `First ${v.toLocaleString()} words`)}
        />
        <Slider
          label="Skip samples shorter than"
          min={0}
          max={3000}
          step={100}
          value={draft.voice_sample_min_words}
          onChange={(v) => set({ voice_sample_min_words: v })}
          format={(v) => (v === 0 ? 'Use every sample' : `${v.toLocaleString()} words`)}
        />
        <Slider
          label="Influence samples"
          min={0}
          max={10}
          value={draft.voice_influence_weight}
          onChange={(v) => set({ voice_influence_weight: v })}
          format={influenceLabel}
        />
        <p className="text-xs text-muted">Your own writing always defines who you are; influences only lend technique.</p>
      </Card>

      <LessonsCard persona={persona} />

      <div className="space-y-3 xl:col-span-2">
        {update.error && <Notice tone="error">{errorText(update.error)}</Notice>}
        <div className="flex flex-wrap justify-between gap-2">
          <div className="flex gap-2">
            <Button loading={update.isPending} disabled={!dirty || !draft.name.trim()} onClick={() => update.mutate({ id: persona.id, body: draft })}>
              Save changes
            </Button>
            {dirty && (
              <Button variant="ghost" onClick={() => setDraft(defaultsFrom(persona))}>
                Discard
              </Button>
            )}
          </div>
          <Button
            variant="danger"
            icon={<Trash2 className="size-4" />}
            onClick={() => {
              if (confirm(`Delete persona “${persona.name}” with all its samples, voice profiles and posts? This cannot be undone.`)) {
                remove.mutate(persona.id, { onSuccess: () => navigate('/personas') })
              }
            }}
          >
            Delete persona
          </Button>
        </div>
      </div>
    </div>
  )
}

function EditableName({ persona }: { persona: PersonaOut }) {
  const { update } = usePersonaMutations()
  const [value, setValue] = useState<string | null>(null)
  if (value === null) {
    return (
      <span className="inline-flex items-center gap-2">
        {persona.name}
        <button
          type="button"
          className="rounded-md p-1 text-muted hover:bg-surface-2 hover:text-fg"
          aria-label="Rename persona"
          onClick={() => setValue(persona.name)}
        >
          <Pencil className="size-4" />
        </button>
      </span>
    )
  }
  const save = () => {
    if (!value.trim() || value.trim() === persona.name) return setValue(null)
    update.mutate({ id: persona.id, body: { name: value.trim() } }, { onSuccess: () => setValue(null) })
  }
  return (
    <form
      className="flex items-center gap-2"
      onSubmit={(e) => {
        e.preventDefault()
        save()
      }}
    >
      <Input
        aria-label="Persona name"
        value={value}
        maxLength={80}
        autoFocus
        onChange={(e) => setValue(e.target.value)}
        onKeyDown={(e) => e.key === 'Escape' && setValue(null)}
        className="h-10 max-w-md text-xl font-bold"
      />
      <Button type="submit" size="sm" icon={<Check className="size-4" />} loading={update.isPending} aria-label="Save name" />
      <Button size="sm" variant="ghost" icon={<X className="size-4" />} onClick={() => setValue(null)} aria-label="Cancel rename" />
    </form>
  )
}

export function DuplicatePersonaDialog({
  persona,
  open,
  onClose,
  initialVersion,
}: {
  persona: PersonaOut
  open: boolean
  onClose: () => void
  initialVersion?: number | null
}) {
  const { duplicate } = usePersonaMutations()
  const navigate = useNavigate()
  const [name, setName] = useState('')
  const [version, setVersion] = useState<number | null>(initialVersion ?? persona.voice_profile_version)
  const [copySamples, setCopySamples] = useState(true)
  return (
    <Dialog open={open} onClose={onClose} title={`New persona from ${persona.name}`}>
      <form
        className="space-y-4"
        onSubmit={(e) => {
          e.preventDefault()
          duplicate.mutate(
            { id: persona.id, body: { name: name.trim(), voice_profile_version: version, copy_samples: copySamples } },
            {
              onSuccess: (created) => {
                onClose()
                navigate(`/personas/${created.id}`)
              },
            },
          )
        }}
      >
        <p className="text-sm text-muted">
          Branch off a separately named persona (say, a playful version for LinkedIn) instead of another version of this one. Its settings start as copies;
          change anything afterwards without touching {persona.name}.
        </p>
        <Field label="New persona name" htmlFor="dup-name">
          <Input
            id="dup-name"
            value={name}
            onChange={(e) => setName(e.target.value)}
            placeholder={`${persona.name} (playful)`}
            required
            maxLength={80}
            autoFocus
          />
        </Field>
        <Field label="Start from voice profile" htmlFor="dup-version">
          <Select id="dup-version" value={version ?? ''} onChange={(e) => setVersion(e.target.value ? Number(e.target.value) : null)}>
            {persona.voice_profile_versions.map((v) => (
              <option key={v.id} value={v.version}>
                v{v.version}
                {v.label ? ` · ${v.label}` : ''}
                {v.version === persona.voice_profile_version ? ' (in use)' : ''}
              </option>
            ))}
            <option value="">None: I will generate a fresh one</option>
          </Select>
        </Field>
        <label className="flex items-center gap-2 text-sm">
          <input type="checkbox" checked={copySamples} onChange={(e) => setCopySamples(e.target.checked)} className="accent-[var(--app-accent)]" />
          Copy the writing samples ({persona.own_samples + persona.influence_samples})
        </label>
        {duplicate.error && <Notice tone="error">{errorText(duplicate.error)}</Notice>}
        <Button type="submit" icon={<Copy className="size-4" />} disabled={!name.trim()} loading={duplicate.isPending}>
          Create persona
        </Button>
      </form>
    </Dialog>
  )
}

export function PersonaPage() {
  const id = Number(useParams().id)
  const { data: persona, isLoading, error } = usePersona(id)
  const { activate } = usePersonaMutations()
  // The tab lives in the URL (?tab=insights), so a reload keeps it and it can be linked.
  const [params, setParams] = useSearchParams()
  const linked = params.get('tab') as Tab | null
  const tab: Tab = linked && TABS.includes(linked) ? linked : 'samples'
  const setTab = (next: Tab) => setParams(next === 'samples' ? {} : { tab: next }, { replace: true })
  const [duplicating, setDuplicating] = useState(false)

  if (isLoading) return <Spinner />
  if (error || !persona) return <Notice tone="error">{error ? errorText(error) : 'Persona not found.'}</Notice>

  const tabs: { id: Tab; label: string }[] = [
    { id: 'samples', label: 'Writing samples' },
    { id: 'voice', label: 'Voice profile' },
    { id: 'insights', label: 'Insights' },
    { id: 'evolution', label: persona.pending_evolutions ? `Evolution (${persona.pending_evolutions})` : 'Evolution' },
    { id: 'settings', label: 'Settings & defaults' },
  ]
  return (
    <>
      <PageHeader
        title={<EditableName key={persona.id} persona={persona} />}
        subtitle={persona.is_active ? 'This persona is on: new posts are written in its voice.' : 'This persona is off.'}
        actions={
          <>
            <Button variant="ghost" icon={<Copy className="size-4" />} onClick={() => setDuplicating(true)}>
              Save as new persona
            </Button>
            {persona.is_active ? (
              <Badge tone="success">On</Badge>
            ) : (
              <Button variant="secondary" onClick={() => activate.mutate(persona.id)}>
                Turn on
              </Button>
            )}
          </>
        }
      />
      <Tabs tabs={tabs} value={tab} onChange={setTab} label="Persona sections" idPrefix="persona" className="mb-6" />
      <div role="tabpanel" id={panelDomId('persona', tab)} aria-labelledby={tabDomId('persona', tab)}>
        {tab === 'samples' && <SamplesTab personaId={persona.id} />}
        {tab === 'voice' && <VoiceProfilePanel personaId={persona.id} />}
        {tab === 'insights' && <InsightsTab personaId={persona.id} onOpenTab={setTab} />}
        {tab === 'evolution' && <EvolutionPanel personaId={persona.id} />}
        {tab === 'settings' && <SettingsTab key={`${persona.id}-${persona.name}`} persona={persona} />}
      </div>
      {duplicating && <DuplicatePersonaDialog persona={persona} open onClose={() => setDuplicating(false)} />}
    </>
  )
}
