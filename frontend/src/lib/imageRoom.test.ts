import { describe, expect, it } from 'vitest'

import type { ImageOut } from '../api/types.gen'
import { canMove, canRemove, currentVersion, forPainter, pickCost, roundCost } from './imageRoom'

const entry = (index: number, current = false) => ({ index, url: '', provider: '', caption: '', created_at: '', current })

describe('image card helpers', () => {
  it('finds the version on show: the marked one, else the newest', () => {
    expect(currentVersion({ history: [entry(0), entry(1, true), entry(2)] } as ImageOut)).toBe(1)
    expect(currentVersion({ history: [entry(0), entry(1)] } as ImageOut)).toBe(1)
    expect(currentVersion({ history: [] } as unknown as ImageOut)).toBe(-1)
  })

  it('keeps the opening image and the meme in place, and a hands-on chart under its code', () => {
    expect(canRemove({ kind: 'diagram', slot_id: 'img2' })).toBe(true)
    expect(canRemove({ kind: 'hero', slot_id: 'hero' }) || canRemove({ kind: 'meme', slot_id: 'meme' })).toBe(false)
    expect(canRemove({ kind: 'hands_on_viz', slot_id: 'img4' })).toBe(true)
    expect(canMove({ kind: 'hands_on_viz', slot_id: 'img4' })).toBe(false)
  })

  it('says what a pick and a new round cost', () => {
    expect(pickCost('meme')).toMatch(/no model call/)
    expect(pickCost('body')).toMatch(/one design call/)
    expect(roundCost('body')).toMatch(/judge picks one/)
  })
})

describe('forPainter', () => {
  const formats = [
    { id: 'nope_yep', label: 'Nope / Yep', group: 'Famous', when_to_use: '' },
    { id: 'blinking', label: 'The double-take blink', group: 'Famous', when_to_use: '', paint_only: true },
  ]

  it('offers paint-only meme formats only while ChatGPT is signed in, and marks them', () => {
    expect(forPainter(formats, []).map((f) => f.id)).toEqual(['nope_yep'])
    expect(forPainter(formats, ['auto', 'claude', 'gemini']).map((f) => f.id)).toEqual(['nope_yep'])
    expect(forPainter(formats, ['auto', 'claude', 'codex']).map((f) => f.label)).toEqual(['Nope / Yep', 'The double-take blink (ChatGPT)'])
  })
})
