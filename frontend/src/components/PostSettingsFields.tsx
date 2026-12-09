import { ChevronDown, RotateCcw } from 'lucide-react'
import { useState, type Dispatch, type SetStateAction } from 'react'

import type { BrandKit, PersonaOut } from '../api/types.gen'
import { PLATFORMS, buildDials, emptyDials, shownDials, type DialsState, type Platform } from '../pages/dials'
import { BrandKitFields } from './BrandKitFields'
import { DialsFields } from './DialsFields'
import { FormulaFields } from './FormulaFields'
import { OpeningFields } from './OpeningFields'
import { Button, Field, Select } from './ui'

/** The settings a post is written with: platform, formula, opening image, and (under Customize) the dials and brand kit.
 * Shared by New post and New series (where every part starts from them). */
export function PostSettingsFields({
  dials,
  setDials,
  persona,
  brief,
  brandKit,
  setBrandKit,
  what = 'post',
}: {
  dials: DialsState
  setDials: Dispatch<SetStateAction<DialsState>>
  persona: PersonaOut | undefined
  brief: string
  /** The post's image brand kit; leave out to hide it (a series sets its look apart). */
  brandKit?: Required<BrandKit>
  setBrandKit?: (kit: Required<BrandKit>) => void
  /** How the summary names what is being written: "post" or "each part". */
  what?: 'post' | 'each part'
}) {
  const [custom, setCustom] = useState(false)
  const set = (patch: Partial<DialsState>) => setDials((d) => ({ ...d, ...patch }))
  const { targetWords, imageCount, humor } = shownDials(dials, persona)
  const platform = dials.platform ?? (persona?.default_platform as Platform | undefined) ?? 'medium'
  const changed = Object.keys(buildDials(dials)).length > 0
  return (
    <>
      <Field label="Publishing on" htmlFor="platform">
        <Select id="platform" value={platform} onChange={(e) => set({ platform: e.target.value as Platform })}>
          {PLATFORMS.map(([value, label]) => (
            <option key={value} value={value}>
              {label}
            </option>
          ))}
        </Select>
      </Field>
      <div className="space-y-3 border-t border-line pt-4">
        <div>
          <h3 className="font-bold">Formula</h3>
          <p className="text-sm text-muted">The shape of the {what === 'post' ? 'post' : 'parts'}. Your voice still writes every sentence.</p>
        </div>
        <FormulaFields
          value={dials.formula}
          onChange={(patch) => set({ formula: { ...dials.formula, ...patch } })}
          defaults={persona?.default_formula}
          brief={brief}
          humor={humor}
        />
      </div>
      <div className="space-y-3 border-t border-line pt-4">
        <div>
          <h3 className="font-bold">Opening image</h3>
          <p className="text-sm text-muted">The first thing readers see, and the {what === 'post' ? 'post’s' : 'part’s'} thumbnail.</p>
        </div>
        <OpeningFields
          style={dials.openingStyle}
          note={dials.openingNote}
          onChange={set}
          defaultStyle={persona?.default_opening_style}
          formula={dials.formula}
          formulaDefaults={persona?.default_formula}
          brief={brief}
          humor={humor}
        />
      </div>
      <button
        type="button"
        className="flex w-full items-center justify-between border-t border-line pt-4 font-bold"
        aria-expanded={custom}
        onClick={() => setCustom((v) => !v)}
      >
        Customize
        <ChevronDown className={`size-5 transition ${custom ? 'rotate-180' : ''}`} aria-hidden />
      </button>
      {!custom ? (
        <p className="text-sm text-muted">
          Using {persona ? `${persona.name}'s` : 'your'} defaults{what === 'post' ? '' : ' for each part'}: about {targetWords.toLocaleString()} words,{' '}
          {imageCount ? `${imageCount} images` : 'about as many images as you use'} (an opening image first, a meme last), humor {humor}/10, style dials as you
          write, topic and article type detected automatically.
          {changed && ` Some settings are customized for this ${what === 'post' ? 'post' : 'series'}.`}
        </p>
      ) : (
        <div className="space-y-5">
          <DialsFields dials={dials} onChange={set} persona={persona} />
          <Button variant="ghost" size="sm" icon={<RotateCcw className="size-4" />} disabled={!changed} onClick={() => setDials(emptyDials)}>
            Reset to persona defaults
          </Button>
          {brandKit && setBrandKit && (
            <div className="space-y-3 border-t border-line pt-4">
              <div>
                <h3 className="font-bold">Image brand kit</h3>
                <p className="text-sm text-muted">The look of this post&rsquo;s images. You can change it later and redraw them.</p>
              </div>
              <BrandKitFields kit={brandKit} onChange={setBrandKit} personaStyle={persona?.visual_style} />
            </div>
          )}
        </div>
      )}
    </>
  )
}
