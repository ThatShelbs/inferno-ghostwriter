import { Field, Input, Switch } from '../../components/ui'
import { parsePalette } from '../../lib/source'

/**
 * Freeform for one image: the house style rules are off (any colors, words in the picture, any characters, any
 * shape), so the author gets exactly what they describe. Safety is not a style rule and stays on.
 */
export function FreeformSwitch({ checked, onChange }: { checked: boolean; onChange: (value: boolean) => void }) {
  return (
    <div className="flex items-start gap-3 rounded-xl border border-line p-3">
      <Switch checked={checked} onChange={onChange} label="Freeform" />
      <span className="text-sm">
        <span className="font-semibold">Freeform:</span> turn the house style rules off for this image. Any colors, words in the picture, any characters, any
        shape: you get exactly what you describe.
        <span className="mt-0.5 block text-xs text-muted">
          Stays on for this image until you turn it off. Still kept: safe SVG, checked numbers on a data opener and the Illustrative-data label.
        </span>
      </span>
    </div>
  )
}

/** This image's own colors, typed as hex; empty means the post's colors. */
export function PaletteField({
  id,
  value,
  onChange,
  hint = 'Three to eight hex colors, separated by spaces. Leave empty to use the post’s colors.',
}: {
  id: string
  value: string
  onChange: (value: string) => void
  hint?: string
}) {
  const { colors, error } = parsePalette(value)
  return (
    <Field label="Colors for this image (optional)" hint={error ?? hint} htmlFor={id}>
      <div className="flex items-center gap-3">
        <Input
          id={id}
          value={value}
          placeholder="#0b3954 #087e8b #bfd7ea #ff5a5f"
          spellCheck={false}
          autoComplete="off"
          aria-invalid={error ? true : undefined}
          className="font-mono text-sm"
          onChange={(e) => onChange(e.target.value)}
        />
        {colors.length > 0 && (
          <span aria-hidden className="flex shrink-0">
            {colors.map((color) => (
              <span
                key={color}
                className="size-5 border-y border-line first:rounded-l-full first:border-l last:rounded-r-full last:border-r"
                style={{ backgroundColor: color }}
              />
            ))}
          </span>
        )}
      </div>
    </Field>
  )
}
