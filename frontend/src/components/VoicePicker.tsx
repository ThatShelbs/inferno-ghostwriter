import { X } from 'lucide-react'
import { useId, useState } from 'react'

import { useReferenceVoices } from '../api/hooks'
import { Button, Field, Input } from './ui'

/** A name box with suggestions from the voices catalog; any name may be typed. `projectId` puts that post's bench first. */
export function VoiceInput({
  id,
  projectId = null,
  value,
  onChange,
  placeholder,
  enabled = true,
}: {
  id: string
  projectId?: number | null
  value: string
  onChange: (value: string) => void
  placeholder?: string
  enabled?: boolean
}) {
  const listId = `${useId()}-voices`
  const voices = useReferenceVoices(projectId, '', enabled)
  return (
    <>
      <Input id={id} list={listId} value={value} maxLength={80} placeholder={placeholder} autoComplete="off" onChange={(e) => onChange(e.target.value)} />
      <datalist id={listId}>
        {(voices.data ?? []).map((v) => (
          <option key={v.name} value={v.name}>
            {v.role}
          </option>
        ))}
      </datalist>
    </>
  )
}

/** A list of people as removable chips, with a box to add more (the persona's favourite and blocked voices). */
export function VoiceChips({
  id,
  label,
  hint,
  names,
  onChange,
  max = 40,
}: {
  id: string
  label: string
  hint: string
  names: string[]
  onChange: (names: string[]) => void
  max?: number
}) {
  const [draft, setDraft] = useState('')
  const add = () => {
    const name = draft.split(/\s+/).join(' ').trim()
    if (name && !names.some((n) => n.toLowerCase() === name.toLowerCase()) && names.length < max) onChange([...names, name])
    setDraft('')
  }
  return (
    <Field label={label} htmlFor={id} hint={hint}>
      {names.length > 0 && (
        <ul className="flex flex-wrap gap-1.5" aria-label={label}>
          {names.map((name) => (
            <li key={name} className="flex items-center gap-1 rounded-full border border-line bg-accent-soft py-0.5 pr-1 pl-2.5 text-sm">
              {name}
              <button
                type="button"
                className="rounded-full p-0.5 text-muted hover:text-fg"
                aria-label={`Remove ${name}`}
                onClick={() => onChange(names.filter((n) => n !== name))}
              >
                <X className="size-3.5" aria-hidden />
              </button>
            </li>
          ))}
        </ul>
      )}
      <form
        className="flex gap-2"
        onSubmit={(e) => {
          e.preventDefault()
          add()
        }}
      >
        <VoiceInput id={id} value={draft} onChange={setDraft} placeholder="Type a name" />
        <Button type="submit" size="sm" variant="secondary" disabled={!draft.trim() || names.length >= max}>
          Add
        </Button>
      </form>
    </Field>
  )
}
