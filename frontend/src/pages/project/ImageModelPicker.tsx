import { Field, Select } from '../../components/ui'
import { cx } from '../../lib/cx'
import { type Maker, type MakerImage, makerChoices, makerInfo } from '../../lib/makers'

/**
 * Who makes this picture: who designs it and whether ChatGPT paints it, in one choice. Every way is listed, so the
 * author always sees what else could make it; one that cannot be used says why (a model not signed in, or a chart that must
 * keep exact values).
 * The judge stays as set in Settings, so no model grades its own work alone.
 */
export function ImageModelPicker({
  id,
  value,
  onChange,
  online,
  image,
  label = 'Who makes it',
}: {
  id: string
  value: Maker
  onChange: (maker: Maker) => void
  /** `useImageModels()`: the optional models signed in now. */
  online: readonly string[]
  /** The image, so ways it cannot be made (painting a chart) are greyed out with the reason. */
  image?: MakerImage | null
  label?: string
}) {
  const choices = makerChoices(online, image)
  const locked = choices.some((c) => c.unavailable && !c.blocked)
  const blocked = choices.find((c) => c.blocked)?.blocked
  return (
    <Field
      label={label}
      hint={
        <>
          {makerInfo(value).hint}
          {blocked && ` ChatGPT can’t paint this one: ${blocked}`}
          {locked && ' More models: sign in under Settings → Optional models.'}
        </>
      }
      htmlFor={id}
    >
      <Select id={id} value={value} onChange={(e) => onChange(e.target.value as Maker)}>
        {choices.map((c) => (
          <option key={c.id} value={c.id} disabled={!!c.unavailable}>
            {c.label}
            {c.unavailable ? ` (${c.unavailable})` : ''}
          </option>
        ))}
      </Select>
    </Field>
  )
}

/**
 * Compare models: tick two or more ways to make the picture; the same idea is drawn once with each and the results
 * sit side by side under the image (each is also a version).
 */
export function MakerChecklist({
  value,
  onChange,
  online,
  image,
}: {
  value: Maker[]
  onChange: (makers: Maker[]) => void
  online: readonly string[]
  image?: MakerImage | null
}) {
  const choices = makerChoices(online, image).filter((c) => c.id !== 'auto')
  const blocked = choices.find((c) => c.blocked)?.blocked
  return (
    <div className="space-y-1.5">
      <div className="flex flex-wrap gap-1.5" role="group" aria-label="Models to compare">
        {choices.map((c) => {
          const on = value.includes(c.id)
          return (
            <button
              key={c.id}
              type="button"
              aria-pressed={on}
              disabled={!!c.unavailable}
              title={c.blocked || c.unavailable || c.hint}
              onClick={() => onChange(on ? value.filter((v) => v !== c.id) : [...value, c.id])}
              className={cx(
                'rounded-full border px-2.5 py-0.5 text-xs disabled:cursor-not-allowed disabled:opacity-50',
                on ? 'border-accent bg-accent-soft font-semibold' : 'border-line hover:border-accent',
              )}
            >
              {c.label}
            </button>
          )
        })}
      </div>
      {blocked && <p className="text-xs text-muted">ChatGPT can’t paint this one: {blocked}</p>}
    </div>
  )
}
