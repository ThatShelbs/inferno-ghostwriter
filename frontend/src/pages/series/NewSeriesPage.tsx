import { FolderGit2, Layers } from 'lucide-react'
import { useState } from 'react'
import { Link, useNavigate } from 'react-router'

import { errorText } from '../../api/client'
import { useActivePersona, useSeriesKinds, useSeriesMutations } from '../../api/hooks'
import { SchemeFields } from '../../components/BrandKitFields'
import { PostSettingsFields } from '../../components/PostSettingsFields'
import { Button, Card, Field, Notice, PageHeader, Slider, Switch, Textarea } from '../../components/ui'
import type { Ramp, Surface } from '../../lib/brandKit'
import { cx } from '../../lib/cx'
import { useHotkey } from '../../lib/hotkeys'
import { BUILD_MODES, FALLBACK_KINDS, MAX_PARTS, MIN_PARTS, type BuildMode, type SeriesKind } from '../../lib/series'
import { buildDials, emptyDials, type DialsState } from '../dials'

const EXAMPLE = `Data visualization for analysts, from the first bar chart to dashboards people trust
- start with choosing the right chart, end with storytelling and dashboards
- every part has a hands-on example in Python`

export function NewSeriesPage() {
  const navigate = useNavigate()
  const { data: persona, isLoading } = useActivePersona()
  const { data: kinds = FALLBACK_KINDS } = useSeriesKinds()
  const { create } = useSeriesMutations()
  const [brief, setBrief] = useState('')
  const [kind, setKind] = useState<SeriesKind>('progression')
  const [parts, setParts] = useState(5)
  const [mode, setMode] = useState<BuildMode | null>(null)
  const [dials, setDials] = useState<DialsState>(emptyDials)
  const [matching, setMatching] = useState(true)
  const [ramp, setRamp] = useState<Ramp>('')
  const [surface, setSurface] = useState<Surface>('')
  const [template, setTemplate] = useState<boolean | null>(null)

  const chosenKind = kinds.find((k) => k.id === kind) ?? FALLBACK_KINDS[0]
  // The kind suggests how to write it and whether parts share a template, until the author picks.
  const buildMode = mode ?? chosenKind.default_build_mode
  const useTemplate = template ?? kind === 'recurring'
  const ready = !!persona?.voice_profile_version
  const canSubmit = ready && brief.trim().length >= 3 && !create.isPending

  const submit = () =>
    create.mutate(
      {
        brief,
        kind,
        part_count: parts,
        persona_id: persona?.id,
        dials: buildDials(dials),
        build_mode: buildMode,
        look: { enabled: matching, ramp, surface, opening_style: dials.openingStyle ?? 'auto', brand_kit: {} },
        template: { enabled: useTemplate, sections: [], notes: '' },
        plan: true,
      },
      { onSuccess: (data) => navigate(`/series/${data.series.id}${data.job_id ? `?job=${data.job_id}` : ''}`) },
    )

  useHotkey(
    'mod+enter',
    (event) => {
      event.preventDefault()
      if (canSubmit) submit()
    },
    true,
  )

  return (
    <>
      <PageHeader
        title="New series"
        actions={
          <Link to="/repos/new">
            <Button variant="secondary" icon={<FolderGit2 className="size-4" />}>
              From a repo or course notebooks
            </Button>
          </Link>
        }
        subtitle={persona ? `Planning as ${persona.name}. First an outline you can edit, then write every part when you are ready.` : undefined}
      />
      {!isLoading && !ready && (
        <div className="mb-6">
          <Notice tone="warn" title={persona ? `${persona.name} has no voice profile yet` : 'No persona is turned on'}>
            <Link className="font-semibold underline" to={persona ? `/personas/${persona.id}` : '/welcome'}>
              {persona ? 'Add your writing and generate the voice profile first.' : 'Run the setup guide.'}
            </Link>
          </Notice>
        </div>
      )}
      <form
        className="grid gap-6 lg:grid-cols-[1fr_22rem]"
        onSubmit={(e) => {
          e.preventDefault()
          if (canSubmit) submit()
        }}
      >
        <Card className="space-y-5">
          <Field label="What is the series about?" hint="A sentence is enough. Name the parts you already have in mind if you like." htmlFor="series-brief">
            <Textarea id="series-brief" rows={7} value={brief} onChange={(e) => setBrief(e.target.value)} placeholder={EXAMPLE} required minLength={3} />
          </Field>
          {!brief.trim() && (
            <Button variant="ghost" size="sm" onClick={() => setBrief(EXAMPLE)}>
              Use an example
            </Button>
          )}
          <fieldset className="space-y-2">
            <legend className="font-semibold">Kind of series</legend>
            <div className="grid gap-2 2xl:grid-cols-3" role="radiogroup" aria-label="Kind of series">
              {kinds.map((k) => (
                <button
                  key={k.id}
                  type="button"
                  role="radio"
                  aria-checked={kind === k.id}
                  onClick={() => setKind(k.id)}
                  className={cx('rounded-xl border px-4 py-3 text-left', kind === k.id ? 'border-accent bg-accent-soft' : 'border-line hover:bg-surface-2')}
                >
                  <span className="block font-semibold">{k.label}</span>
                  <span className="block text-sm text-muted">{k.hint}</span>
                  <span className="mt-1 block text-xs text-muted italic">e.g. {k.example}</span>
                </button>
              ))}
            </div>
          </fieldset>
          <Slider label="Number of parts" value={parts} min={MIN_PARTS} max={MAX_PARTS} onChange={setParts} format={(n) => `${n} parts`} />
          <fieldset className="space-y-2">
            <legend className="font-semibold">How to write them</legend>
            <div className="grid gap-2 xl:grid-cols-2" role="radiogroup" aria-label="How to write them">
              {BUILD_MODES.map(([value, title, hint]) => (
                <button
                  key={value}
                  type="button"
                  role="radio"
                  aria-checked={buildMode === value}
                  onClick={() => setMode(value)}
                  className={cx(
                    'rounded-xl border px-4 py-3 text-left',
                    buildMode === value ? 'border-accent bg-accent-soft' : 'border-line hover:bg-surface-2',
                  )}
                >
                  <span className="block font-semibold">{title}</span>
                  <span className="block text-sm text-muted">{hint}</span>
                </button>
              ))}
            </div>
            <p className="text-xs text-muted">You choose again when you write; planning costs one call and writes nothing yet.</p>
          </fieldset>
          <div className="space-y-3 rounded-xl border border-line px-4 py-3">
            <div className="flex items-center justify-between gap-4">
              <div>
                <p className="font-semibold">Matching look</p>
                <p className="text-sm text-muted">
                  Every part&rsquo;s images share one color scheme (and the opening style you pick), so the series looks like a set.
                </p>
              </div>
              <Switch checked={matching} label="Matching look" onChange={setMatching} />
            </div>
            {matching && (
              <SchemeFields
                ramp={ramp}
                surface={surface}
                idPrefix="series-"
                onChange={(patch) => {
                  if (patch.ramp !== undefined) setRamp(patch.ramp)
                  if (patch.surface !== undefined) setSurface(patch.surface)
                }}
              />
            )}
            {matching && !ramp && <p className="text-xs text-muted">Left on &ldquo;Take turns&rdquo;, one scheme is picked for the whole series.</p>}
          </div>
          <div className="flex items-center justify-between gap-4 rounded-xl border border-line px-4 py-3">
            <div>
              <p className="font-semibold">Recurring template</p>
              <p className="text-sm text-muted">Every part keeps the same sections in the same order (and the same formula), so readers know what to expect.</p>
            </div>
            <Switch checked={useTemplate} label="Recurring template" onChange={setTemplate} />
          </div>
          {create.error && <Notice tone="error">{errorText(create.error)}</Notice>}
          <Button
            type="submit"
            variant="flame"
            size="lg"
            icon={<Layers className="size-5" />}
            disabled={!canSubmit}
            loading={create.isPending}
            title="Ctrl/Cmd + Enter"
          >
            Plan the series
          </Button>
        </Card>
        <Card className="h-fit space-y-5">
          <PostSettingsFields dials={dials} setDials={setDials} persona={persona} brief={brief} what="each part" />
        </Card>
      </form>
    </>
  )
}
