import type { PersonaOut } from '../api/types.gen'
import {
  STYLE_DIALS,
  TOPICS,
  autoImageCount,
  personaStyle,
  shownDials,
  styleLabel,
  type DialsState,
  type Education,
  type HandsOnCharts,
  type IncludeCode,
} from '../pages/dials'
import { REFERENCE_KINDS, autoReferenceCount, type ReferenceKind } from '../lib/references'
import { Field, Input, Select, Slider } from './ui'

/** The post customization controls shared by the new-post page and the post settings dialog (everything but platform). */
export function DialsFields({
  dials,
  onChange,
  persona,
  idPrefix = '',
}: {
  dials: DialsState
  onChange: (patch: Partial<DialsState>) => void
  persona: PersonaOut | undefined
  idPrefix?: string
}) {
  const { targetWords, imageCount, referenceCount, humor, education, includeCode, handsOnCharts } = shownDials(dials, persona)
  const kinds = dials.referenceKinds ?? REFERENCE_KINDS.map((k) => k.kind)
  const toggleKind = (kind: ReferenceKind, on: boolean) => {
    const next = REFERENCE_KINDS.map((k) => k.kind).filter((k) => (k === kind ? on : kinds.includes(k)))
    if (next.length) onChange({ referenceKinds: next.length === REFERENCE_KINDS.length ? null : next })
  }
  const id = (name: string) => `${idPrefix}${name}`
  return (
    <div className="space-y-5">
      <Slider
        label="Target length"
        min={500}
        max={5000}
        step={100}
        value={targetWords}
        onChange={(v) => onChange({ targetWords: v })}
        format={(v) => `${v.toLocaleString()} words`}
      />
      <div className="space-y-2">
        <label className="flex items-center gap-2 text-sm">
          <input
            type="checkbox"
            checked={imageCount === null}
            onChange={(e) => onChange({ imageCount: e.target.checked ? null : autoImageCount(targetWords) })}
            className="accent-[var(--app-accent)]"
          />
          Choose the number of images automatically
        </label>
        {imageCount !== null && <Slider label="Images" min={2} max={22} value={imageCount} onChange={(v) => onChange({ imageCount: v })} />}
      </div>
      <div className="space-y-2">
        <label className="flex items-center gap-2 text-sm">
          <input
            type="checkbox"
            checked={referenceCount === null}
            onChange={(e) => onChange({ referenceCount: e.target.checked ? null : autoReferenceCount(targetWords) })}
            className="accent-[var(--app-accent)]"
          />
          Choose the number of references automatically (~{autoReferenceCount(targetWords)})
        </label>
        {referenceCount !== null && (
          <Slider
            label="References"
            min={0}
            max={12}
            value={referenceCount}
            onChange={(v) => onChange({ referenceCount: v })}
            format={(v) => (v === 0 ? 'None' : `${v} sources, quotes and resources`)}
          />
        )}
        {referenceCount !== 0 && (
          <fieldset className="space-y-1">
            <legend className="text-sm font-semibold">Kinds of references</legend>
            <div className="grid gap-1 sm:grid-cols-2">
              {REFERENCE_KINDS.map(({ kind, label, hint }) => (
                <label key={kind} className="flex items-center gap-2 text-sm" title={hint}>
                  <input
                    type="checkbox"
                    checked={kinds.includes(kind)}
                    onChange={(e) => toggleKind(kind, e.target.checked)}
                    className="accent-[var(--app-accent)]"
                    aria-describedby={id(`kind-${kind}-hint`)}
                  />
                  {label}
                  <span id={id(`kind-${kind}-hint`)} className="sr-only">
                    {hint}
                  </span>
                </label>
              ))}
            </div>
          </fieldset>
        )}
        {referenceCount !== 0 && (kinds.includes('quote') || kinds.includes('social_post')) && (
          <Field
            label="Who to quote"
            htmlFor={id('reference-note')}
            hint="Optional. Names or a direction for quotes and social posts in this post. Left empty, the app rotates through people who fit the topic."
          >
            <Input
              id={id('reference-note')}
              value={dials.referenceNote}
              maxLength={300}
              placeholder="e.g. practitioners, not academics; Hadley Wickham if possible"
              onChange={(e) => onChange({ referenceNote: e.target.value })}
            />
          </Field>
        )}
      </div>
      <Slider label="Humor" min={0} max={10} value={humor} onChange={(v) => onChange({ humor: v })} format={(v) => `${v}/10`} />
      {STYLE_DIALS.map(({ key, label, low, high }) => (
        <Slider
          key={key}
          label={label}
          min={0}
          max={10}
          value={dials.style[key] ?? personaStyle(persona, key)}
          onChange={(v) => onChange({ style: { ...dials.style, [key]: v } })}
          format={(v) => styleLabel(v, low, high)}
        />
      ))}
      <Field label="Education level" htmlFor={id('education')}>
        <Select id={id('education')} value={education} onChange={(e) => onChange({ education: e.target.value as Education })}>
          <option value="beginner">Beginner: explain everything</option>
          <option value="intermediate">Intermediate: practical how and why</option>
          <option value="expert">Expert: trade-offs and depth</option>
        </Select>
      </Field>
      <Field label="Audience" hint="Leave empty for your usual readers." htmlFor={id('audience')}>
        <Input
          id={id('audience')}
          value={dials.audience}
          maxLength={200}
          onChange={(e) => onChange({ audience: e.target.value })}
          placeholder="Data science managers at big companies"
        />
      </Field>
      <Field label="Topic" htmlFor={id('topic')}>
        <Select id={id('topic')} value={dials.topic} onChange={(e) => onChange({ topic: e.target.value })}>
          <option value="">Detect automatically</option>
          {TOPICS.map((t) => (
            <option key={t}>{t}</option>
          ))}
        </Select>
      </Field>
      <Field label="Code snippets and prompts" htmlFor={id('code')}>
        <Select id={id('code')} value={includeCode} onChange={(e) => onChange({ includeCode: e.target.value as IncludeCode })}>
          <option value="auto">Where they help</option>
          <option value="yes">Yes, include them</option>
          <option value="no">No code</option>
        </Select>
      </Field>
      <Field
        label="Real-data or Illustrative charts"
        htmlFor={id('handson')}
        hint="For new drafts only (switch an existing chart on its card). A Real-data chart is drawn by running the example code above it on a real dataset (needs “Run example code” in Settings). An Illustrative chart uses made-up values that show the idea. Automatic picks Real-data charts for hands-on posts and briefs that analyze a real dataset."
      >
        <Select id={id('handson')} value={handsOnCharts} onChange={(e) => onChange({ handsOnCharts: e.target.value as HandsOnCharts })}>
          <option value="auto">Automatic (Real-data charts for hands-on or real-dataset posts)</option>
          <option value="lots">Real-data charts: one per code example</option>
          <option value="few">A few Real-data charts, the rest Illustrative</option>
          <option value="none">Illustrative charts only</option>
        </Select>
      </Field>
    </div>
  )
}
