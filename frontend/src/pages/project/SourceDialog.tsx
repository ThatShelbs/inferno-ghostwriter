import { Check, Download, RotateCcw } from 'lucide-react'
import { useState } from 'react'

import type { ImageOut, ImageSourceOut } from '../../api/types.gen'
import { Tabs } from '../../components/tabs'
import { Button, Dialog, Field, Input, Notice, Spinner, Textarea } from '../../components/ui'
import {
  chartForm,
  jsonProblem,
  leaves,
  parseObject,
  parsePalette,
  pretty,
  sameColors,
  setAt,
  setChartCell,
  setChartField,
  typedNumber,
} from '../../lib/source'
import { panelDomId, tabDomId } from '../../lib/tabs'
import { PaletteField } from './ImageRules'

type View = 'form' | 'source'

/** What Apply sends: the changed source and/or this image's own colors (null = leave as it is). */
export interface SourceChange {
  text: string | null
  palette: string[] | null
}

/** The kinds with a form view beside their source: the same JSON as fields. */
const FORMS = new Set(['diagram', 'vega'])

const VIEWS = [
  { id: 'form', label: 'Form' },
  { id: 'source', label: 'Source' },
] as const

/**
 * Source: see and change what made the picture. A drawing's SVG, a chart's Vega-Lite spec, a diagram's labels and
 * values, a meme's words and cast, or the prompt ChatGPT painted from, with the brief and what the judge said. Apply
 * draws it again exactly as written (code-drawn pictures at once, with no model call) and keeps the old version.
 */
export function SourceDialog({
  image,
  source,
  loadError,
  saving,
  error,
  onApply,
  onBrief,
  briefSaving,
  onClose,
}: {
  image: ImageOut
  /** Undefined while it loads. */
  source?: ImageSourceOut
  loadError?: string | null
  saving: boolean
  /** Why the server refused the last Apply (shown beside the editor; nothing was changed). */
  error?: string | null
  onApply: (change: SourceChange) => void
  onBrief: (brief: string) => void
  briefSaving?: boolean
  onClose: () => void
}) {
  return (
    <Dialog open onClose={onClose} title={source ? `Source: ${source.label}` : 'Source'} wide>
      {loadError ? (
        <Notice tone="error">{loadError}</Notice>
      ) : source ? (
        // Keyed by what is on show, so a new version (after Apply) starts from its own source.
        <Editor
          key={`${image.url}:${source.text.length}`}
          image={image}
          source={source}
          saving={saving}
          error={error}
          onApply={onApply}
          onBrief={onBrief}
          briefSaving={briefSaving}
        />
      ) : (
        <Spinner label="Loading the source…" />
      )}
    </Dialog>
  )
}

function Editor({
  image,
  source,
  saving,
  error,
  onApply,
  onBrief,
  briefSaving,
}: {
  image: ImageOut
  source: ImageSourceOut
  saving: boolean
  error?: string | null
  onApply: (change: SourceChange) => void
  onBrief: (brief: string) => void
  briefSaving?: boolean
}) {
  const [text, setText] = useState(source.text)
  const hasForm = FORMS.has(source.kind) && parseObject(source.text) !== null
  const [view, setView] = useState<View>(hasForm ? 'form' : 'source')
  const own = image.palette ?? []
  const [colors, setColors] = useState(own.join(' '))
  const [brief, setBrief] = useState(source.brief ?? '')
  // What the last Apply sent: a refusal is shown only while that is still what the author sees.
  const [tried, setTried] = useState<string | null>(null)
  const palette = parsePalette(colors)
  const recolored = !palette.error && !sameColors(palette.colors, own)
  const changed = text.trim() !== source.text.trim()
  const json = source.language === 'json'
  const problem = json && changed ? jsonProblem(text) : ''
  const spec = json ? parseObject(text) : null
  const painting = source.kind === 'paint_prompt'
  const prefix = `source-${image.id}`
  const editorId = `${prefix}-text`
  const editable = source.editable !== false
  const attempt = JSON.stringify([colors, text])
  const refused = error && tried === attempt ? error : null

  return (
    <form
      className="space-y-4"
      onSubmit={(e) => {
        e.preventDefault()
        setTried(attempt)
        onApply({ text: changed ? text : null, palette: recolored ? palette.colors : null })
      }}
    >
      <p className="text-sm text-muted">
        {source.hint} The version on show stays in Versions, and Undo on the card brings it back.
        {painting ? '' : ' Your source is used exactly as written: nothing is restyled.'}
      </p>
      {(source.score != null || source.pending_fix) && (
        <div className="rounded-xl border border-line bg-surface-2 px-3 py-2 text-xs text-muted" aria-label="What the judge said">
          {source.score != null && (
            <p>
              <span className="font-semibold text-fg">Judge: {Number(source.score).toFixed(1).replace(/\.0$/, '')}/10</span>
              {source.reads_as ? ` · reads as: ${source.reads_as}` : ''}
            </p>
          )}
          {source.pending_fix && (
            <p>
              <span className="font-semibold text-fg">Fix the judge asked for</span> (the next Redraw applies it): {source.pending_fix}
            </p>
          )}
        </div>
      )}

      {hasForm && <Tabs tabs={VIEWS} value={view} onChange={setView} label="How to edit it" idPrefix={prefix} variant="segmented" />}

      {hasForm && view === 'form' ? (
        <div role="tabpanel" id={panelDomId(prefix, 'form')} aria-labelledby={tabDomId(prefix, 'form')} className="space-y-3">
          {spec === null ? (
            <Notice tone="warn">The source is not valid JSON right now. Fix it in the Source tab (or Reset) to use the form.</Notice>
          ) : source.kind === 'vega' ? (
            <ChartFields prefix={prefix} spec={spec} onChange={(next) => setText(pretty(next))} disabled={!editable} />
          ) : (
            <DiagramFields prefix={prefix} spec={spec} onChange={(next) => setText(pretty(next))} disabled={!editable} />
          )}
        </div>
      ) : (
        <div
          role={hasForm ? 'tabpanel' : undefined}
          id={hasForm ? panelDomId(prefix, 'source') : undefined}
          aria-labelledby={hasForm ? tabDomId(prefix, 'source') : undefined}
        >
          <Field
            label={painting ? 'Prompt' : source.label}
            htmlFor={editorId}
            hint={problem ? `Not valid JSON yet: ${problem}` : painting ? 'ChatGPT paints from these words exactly: no art direction is added.' : undefined}
          >
            <Textarea
              id={editorId}
              rows={painting ? 10 : 22}
              value={text}
              readOnly={!editable}
              spellCheck={painting}
              autoCapitalize="off"
              autoCorrect="off"
              wrap={source.language === 'svg' ? 'off' : 'soft'}
              aria-invalid={problem || refused ? true : undefined}
              className={painting ? 'text-sm' : 'font-mono text-xs leading-snug'}
              onChange={(e) => setText(e.target.value)}
            />
          </Field>
        </div>
      )}

      <PaletteField
        id={`${prefix}-palette`}
        value={colors}
        onChange={setColors}
        hint={
          source.recolors
            ? 'Three to eight hex colors, or empty for the post’s colors. Code colors this picture, so Apply redraws it in them at once.'
            : 'Three to eight hex colors, or empty for the post’s colors. Used from the next Redraw or Edit (this picture’s colors are in its source).'
        }
      />

      {refused && <Notice tone="error">{refused}</Notice>}
      <div className="flex flex-wrap items-center gap-2">
        <Button
          type="submit"
          icon={<Check className="size-4" />}
          loading={saving}
          disabled={!editable || (!changed && !recolored) || !!problem || !!palette.error || !text.trim()}
        >
          {painting && changed ? 'Paint from this prompt' : 'Apply'}
        </Button>
        <Button
          variant="ghost"
          icon={<RotateCcw className="size-4" />}
          disabled={!changed && colors === own.join(' ')}
          onClick={() => {
            setText(source.text)
            setColors(own.join(' '))
          }}
        >
          Reset
        </Button>
        <a
          href={`/api/images/${image.id}/source/file`}
          download
          className="ml-auto inline-flex h-10 items-center gap-2 rounded-lg px-3 text-sm font-semibold text-fg hover:bg-surface-2"
        >
          <Download className="size-4" aria-hidden />
          Download
        </a>
      </div>

      <div className="space-y-2 border-t border-line pt-4">
        <Field
          label="Brief"
          htmlFor={`${prefix}-brief`}
          hint="What this image is asked to show. Ideas and new pitches are made from it; saving it changes no picture."
        >
          <Textarea id={`${prefix}-brief`} rows={2} maxLength={2000} value={brief} onChange={(e) => setBrief(e.target.value)} />
        </Field>
        <Button
          size="sm"
          variant="secondary"
          loading={briefSaving}
          disabled={brief.trim() === (source.brief ?? '').trim() || !brief.trim()}
          onClick={() => onBrief(brief.trim())}
        >
          Save brief
        </Button>
      </div>
    </form>
  )
}

/** A diagram as fields: every label, note and number of the filled template. Its structure is changed in Source. */
function DiagramFields({
  prefix,
  spec,
  onChange,
  disabled,
}: {
  prefix: string
  spec: Record<string, unknown>
  onChange: (spec: Record<string, unknown>) => void
  disabled?: boolean
}) {
  const fields = leaves(spec)
  if (fields.length === 0) return <Notice tone="info">This diagram has no words or numbers to change here. Use the Source tab.</Notice>
  return (
    <div className="grid gap-3 sm:grid-cols-2">
      {fields.map((field) => {
        const id = `${prefix}-f-${field.path.join('-')}`
        const number = typeof field.value === 'number'
        const long = !number && String(field.value).length > 48
        const update = (typed: string) => onChange(setAt(spec, field.path, number ? typedNumber(typed) : typed))
        return (
          <div key={id} className={long ? 'sm:col-span-2' : undefined}>
            <Field label={<span className="inline-block text-xs font-semibold text-muted first-letter:uppercase">{field.label}</span>} htmlFor={id}>
              {long ? (
                <Textarea id={id} rows={2} value={String(field.value)} disabled={disabled} onChange={(e) => update(e.target.value)} />
              ) : (
                <Input
                  id={id}
                  value={String(field.value)}
                  inputMode={number ? 'decimal' : undefined}
                  disabled={disabled}
                  onChange={(e) => update(e.target.value)}
                />
              )}
            </Field>
          </div>
        )
      })}
    </div>
  )
}

/** A chart as fields: its titles and its data rows. Marks, encodings and everything else are changed in Source. */
function ChartFields({
  prefix,
  spec,
  onChange,
  disabled,
}: {
  prefix: string
  spec: Record<string, unknown>
  onChange: (spec: Record<string, unknown>) => void
  disabled?: boolean
}) {
  const form = chartForm(spec)
  const titles: { key: 'title' | 'subtitle' | 'x' | 'y'; label: string; value: string | null }[] = [
    { key: 'title', label: 'Title', value: form.title },
    { key: 'subtitle', label: 'Subtitle', value: form.subtitle },
    { key: 'x', label: 'X-axis title', value: form.x },
    { key: 'y', label: 'Y-axis title', value: form.y },
  ]
  return (
    <div className="space-y-3">
      <div className="grid gap-3 sm:grid-cols-2">
        {titles
          .filter((t) => t.value !== null)
          .map((t) => (
            <Field key={t.key} label={<span className="text-xs font-semibold text-muted">{t.label}</span>} htmlFor={`${prefix}-c-${t.key}`}>
              <Input
                id={`${prefix}-c-${t.key}`}
                value={t.value ?? ''}
                disabled={disabled}
                onChange={(e) => onChange(setChartField(spec, t.key, e.target.value))}
              />
            </Field>
          ))}
      </div>
      {form.rows.length > 0 ? (
        <div className="max-h-72 overflow-auto rounded-xl border border-line">
          {/* The card sits inside the article, whose table styles (block, cell borders) are for the post's own tables. */}
          <table className="mb-0! table! w-full text-sm">
            <caption className="sr-only">The chart’s data: one row per mark</caption>
            <thead className="sticky top-0 bg-surface-2 text-left text-xs text-muted">
              <tr>
                {form.columns.map((column) => (
                  <th key={column} scope="col" className="border-0! px-2! py-1.5! font-semibold">
                    {column}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {form.rows.map((row, r) => (
                <tr key={r} className="border-t border-line">
                  {form.columns.map((column) => (
                    <td key={column} className="border-0! p-1!">
                      <Input
                        aria-label={`${column}, row ${r + 1}`}
                        value={row[column] === null || row[column] === undefined ? '' : String(row[column])}
                        inputMode={typeof row[column] === 'number' ? 'decimal' : undefined}
                        disabled={disabled}
                        className="h-8 text-sm"
                        onChange={(e) => onChange(setChartCell(spec, r, column, e.target.value))}
                      />
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <Notice tone="info">This chart’s data is not a simple table. Change it in the Source tab.</Notice>
      )}
      <p className="text-xs text-muted">Bars, lines, colors per series and everything else are in the Source tab.</p>
    </div>
  )
}
