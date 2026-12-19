import { ChevronDown, Dices, ImagePlus, X } from 'lucide-react'
import { useRef, useState } from 'react'

import type { Maker } from '../../api/hooks'
import type { ImageOut, RedrawIn, RemixDimensionOut } from '../../api/types.gen'
import { Button, Dialog, Field, Select, Switch, Textarea } from '../../components/ui'
import { cx } from '../../lib/cx'
import { ASPECT_LABEL, STEER_CHIPS, toggleSteer } from '../../lib/imageRoom'
import { remixSummary } from '../../lib/remix'
import { readyMakers } from '../../lib/makers'
import { parsePalette, sameColors } from '../../lib/source'
import { ImageModelPicker, MakerChecklist } from './ImageModelPicker'
import { FreeformSwitch, PaletteField } from './ImageRules'

const SURPRISE = 'auto'

/** An in-body image's shape: '' = its kind's own. */
export type ImageAspect = NonNullable<RedrawIn['aspect']>

/** The house-rule choices a redraw changes for this image from now on; a key left out stays as it is. */
export interface ImageRules {
  freeform?: boolean
  palette?: string[]
}

/** One-click steers: each fills the note (a chip that is on shows as pressed). */
export function SteerChips({ note, onChange, label = 'Quick steers' }: { note: string; onChange: (note: string) => void; label?: string }) {
  const on = new Set(
    note
      .split(/\s*;\s*/)
      .map((p) => p.trim().toLowerCase())
      .filter(Boolean),
  )
  return (
    <div className="flex flex-wrap gap-1.5" role="group" aria-label={label}>
      {STEER_CHIPS.map((chip) => (
        <button
          key={chip}
          type="button"
          aria-pressed={on.has(chip.toLowerCase())}
          onClick={() => onChange(toggleSteer(note, chip))}
          className={cx(
            'rounded-full border px-2.5 py-0.5 text-xs',
            on.has(chip.toLowerCase()) ? 'border-accent bg-accent-soft font-semibold' : 'border-line hover:border-accent',
          )}
        >
          {chip}
        </button>
      ))}
    </div>
  )
}

/**
 * Redraw with options: steer it in a word or two, pin what it experiments with (colors, who is in it, staging,
 * medium), skip the critique, pick the model, or give it a style reference. The plain Redraw button is the same
 * redraw with every option left to the app.
 */
export function RedrawDialog({
  open,
  onClose,
  image,
  dimensions,
  onRedraw,
  online = [],
  referenceUrl,
  onReference,
  onClearReference,
}: {
  open: boolean
  onClose: () => void
  image: ImageOut
  /** The whole catalog; only the dimensions this image can vary are shown */
  dimensions: RemixDimensionOut[]
  /**
   * `aspect` is undefined when the shape is left as it is; `compare` (two or more) draws it once with each; `rules` is
   * passed only when Freeform or the image's own colors were changed here.
   */
  onRedraw: (tweaks: Record<string, string>, improve: boolean, note: string, maker: Maker, aspect?: ImageAspect, compare?: Maker[], rules?: ImageRules) => void
  /** `useImageModels()`: the optional models signed in now. */
  online?: readonly string[]
  /** The author's style reference for this image, if any, and how to set or clear it. */
  referenceUrl?: string | null
  onReference?: (file: File) => void
  onClearReference?: () => void
}) {
  const [picks, setPicks] = useState<Record<string, string>>({})
  const [improve, setImprove] = useState(true)
  const [note, setNote] = useState('')
  const [model, setModel] = useState<Maker>('auto')
  const [comparing, setComparing] = useState(false)
  const [compare, setCompare] = useState<Maker[]>([])
  const canCompare = readyMakers(online, image).filter((m) => m.id !== 'auto').length >= 2
  const [aspect, setAspect] = useState<ImageAspect>((image.aspect ?? '') as ImageAspect)
  const [freeform, setFreeform] = useState(!!image.freeform)
  const own = image.palette ?? []
  const [colors, setColors] = useState(own.join(' '))
  const palette = parsePalette(colors)
  const fileInput = useRef<HTMLInputElement>(null)
  const shown = dimensions.filter((d) => (image.remix_dimensions ?? []).includes(d.id))
  const last = remixSummary(image.remix)
  const pinned = Object.fromEntries(Object.entries(picks).filter(([, id]) => id && id !== SURPRISE))
  const upload = image.provider === 'upload'
  const shapes = image.aspects ?? []
  const [more, setMore] = useState(!!(image.aspect || image.freeform || own.length > 0 || referenceUrl))
  // What is set under More options, so a closed section never hides a choice in force.
  const moreSummary = [
    aspect && `shape ${aspect}`,
    referenceUrl && 'style reference',
    freeform && 'Freeform',
    palette.colors.length > 0 && 'own colors',
    comparing && 'comparing models',
    Object.keys(pinned).length > 0 && `${Object.keys(pinned).length} pinned`,
  ]
    .filter(Boolean)
    .join(' · ')

  return (
    <Dialog open={open} onClose={onClose} title="Redraw options">
      <form
        className="space-y-4"
        onSubmit={(e) => {
          e.preventDefault()
          const shape = aspect !== (image.aspect ?? '') ? aspect : undefined
          const rules: ImageRules = {}
          if (freeform !== !!image.freeform) rules.freeform = freeform
          if (!palette.error && !sameColors(palette.colors, own)) rules.palette = palette.colors
          if (comparing && compare.length >= 2) onRedraw({}, false, note.trim(), 'auto', shape, compare)
          else if (Object.keys(rules).length > 0) onRedraw(pinned, improve, note.trim(), model, shape, undefined, rules)
          else onRedraw(pinned, improve, note.trim(), model, shape)
        }}
      >
        <p className="text-sm text-muted">
          {upload ? (
            'Your picture is drawn again in this post’s style, so you can edit it and build on it. It stays in Versions.'
          ) : (
            <>
              <span className="font-semibold text-fg">Keep the idea, steer the redraw.</span> The same idea, drawn better. Steer it, or leave everything as it
              is. To change one detail only, use Edit. The current version stays in Versions.
            </>
          )}
        </p>
        {last && <p className="text-xs text-muted">Last redraw: {last}</p>}
        <Field label="Steer it (optional)" hint="Tap a quick steer or say it in your own words." htmlFor={`redraw-note-${image.id}`}>
          <div className="space-y-2">
            <SteerChips note={note} onChange={setNote} />
            <Textarea id={`redraw-note-${image.id}`} rows={2} maxLength={2000} value={note} onChange={(e) => setNote(e.target.value)} />
          </div>
        </Field>

        {!comparing && <ImageModelPicker id={`remix-model-${image.id}`} value={model} onChange={setModel} online={online} image={image} />}
        {!upload && !comparing && (
          <div className="flex items-center gap-3">
            <Switch checked={improve} onChange={setImprove} label="Critique first" />
            <span className="text-sm">Let Claude critique the current picture first and fix its weakest point</span>
          </div>
        )}
        {/* What authors rarely change (Shape, a style reference and own colors were never set in the history this was
            measured on; Freeform on 6 of 263 images) waits here, open by itself when any of it is already set. */}
        <div className="rounded-xl border border-line">
          <button
            type="button"
            aria-expanded={more}
            onClick={() => setMore(!more)}
            className="flex w-full items-center justify-between px-3 py-2 text-left text-sm font-semibold"
          >
            More options
            <span className="ml-2 flex-1 truncate text-xs font-normal text-muted">{moreSummary}</span>
            <ChevronDown className={cx('size-4 shrink-0 transition-transform', more && 'rotate-180')} aria-hidden />
          </button>
          {more && (
            <div className="space-y-4 border-t border-line p-3">
              {shown.length > 0 && !upload && (
                <div className="space-y-3">
                  <p className="text-xs text-muted">Experiment with… anything left on Surprise me is picked for you, avoiding what the last redraws tried.</p>
                  {shown.map((dimension) => {
                    const id = `remix-${image.id}-${dimension.id}`
                    const chosen = dimension.options.find((o) => o.id === picks[dimension.id])
                    return (
                      <Field key={dimension.id} label={dimension.label} htmlFor={id}>
                        <div className="flex items-center gap-3">
                          <Select id={id} value={picks[dimension.id] ?? SURPRISE} onChange={(e) => setPicks({ ...picks, [dimension.id]: e.target.value })}>
                            <option value={SURPRISE}>Surprise me</option>
                            {dimension.options.map((option) => (
                              <option key={option.id} value={option.id}>
                                {option.label}
                              </option>
                            ))}
                          </Select>
                          {chosen && (chosen.swatch ?? []).length > 0 && (
                            <span aria-hidden className="flex shrink-0">
                              {(chosen.swatch ?? []).map((color) => (
                                <span key={color} className="size-4 first:rounded-l-full last:rounded-r-full" style={{ backgroundColor: color }} />
                              ))}
                            </span>
                          )}
                        </div>
                      </Field>
                    )
                  })}
                </div>
              )}
              {shapes.length > 0 && (
                <Field
                  label="Shape"
                  htmlFor={`redraw-aspect-${image.id}`}
                  hint="Charts and Claude drawings are made in this shape. A GPT painting takes the closest of its three shapes (3:2, square, 2:3); a code-drawn diagram template is drawn freehand instead in any shape but 16:9."
                >
                  <Select id={`redraw-aspect-${image.id}`} value={aspect} onChange={(e) => setAspect(e.target.value as ImageAspect)}>
                    <option value="">Its usual shape</option>
                    {shapes.map((id) => (
                      <option key={id} value={id}>
                        {ASPECT_LABEL[id] ?? id}
                      </option>
                    ))}
                  </Select>
                </Field>
              )}

              {onReference && (
                <div className="flex flex-wrap items-center gap-3 rounded-xl border border-line p-3" aria-label="Style reference">
                  {referenceUrl ? <img src={referenceUrl} alt="Your style reference" className="h-12 rounded-md border border-line" /> : null}
                  <p className="min-w-48 flex-1 text-xs text-muted">
                    {referenceUrl
                      ? 'Every draw of this image aims for the look of your reference (never its content).'
                      : 'Make it like this: attach any image whose look you want; the designer and the judge both see it.'}
                  </p>
                  <Button size="sm" variant="secondary" icon={<ImagePlus className="size-4" />} onClick={() => fileInput.current?.click()}>
                    {referenceUrl ? 'Change reference' : 'Add a style reference'}
                  </Button>
                  {referenceUrl && onClearReference && (
                    <Button size="sm" variant="ghost" icon={<X className="size-4" />} onClick={onClearReference}>
                      Remove
                    </Button>
                  )}
                  <input
                    ref={fileInput}
                    type="file"
                    accept="image/*"
                    className="hidden"
                    aria-label="Upload a style reference"
                    onChange={(e) => {
                      const file = e.target.files?.[0]
                      if (file) onReference(file)
                      e.target.value = ''
                    }}
                  />
                </div>
              )}

              {!comparing && (
                <>
                  <FreeformSwitch checked={freeform} onChange={setFreeform} />
                  <PaletteField id={`redraw-palette-${image.id}`} value={colors} onChange={setColors} />
                </>
              )}

              {!upload && (
                <div className="space-y-2 rounded-xl border border-line p-3">
                  <div className="flex items-center gap-3">
                    <Switch checked={comparing} onChange={setComparing} label="Compare models" />
                    <span className="text-sm">
                      <span className="font-semibold">Compare models:</span> draw this idea once with each model you tick and pick from them side by side.
                    </span>
                  </div>
                  {comparing && (
                    <>
                      <MakerChecklist value={compare} onChange={setCompare} online={online} image={image} />
                      <p className="text-xs text-muted">
                        {canCompare
                          ? 'Each result is also kept in Versions. Steers apply to every model; pins and the critique are skipped so only the model changes.'
                          : 'Only Claude is signed in. Sign in to ChatGPT or Gemini under Settings to compare.'}
                      </p>
                    </>
                  )}
                </div>
              )}
            </div>
          )}
        </div>
        <Button type="submit" icon={<Dices className="size-4" />} disabled={comparing ? compare.length < 2 : !!palette.error}>
          {comparing ? `Draw with ${compare.length} models` : 'Redraw'}
        </Button>
      </form>
    </Dialog>
  )
}
