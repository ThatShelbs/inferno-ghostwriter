import { describe, expect, it } from 'vitest'

import type { ImageOut } from '../api/types.gen'
import { canMove, canRemove, currentVersion, forPainter, judgeCannotSee, looksLikeNewWords, pickCost, roundCost } from './imageRoom'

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

describe('looksLikeNewWords', () => {
  // Real edit instructions from one author's history (LOOP.md, loop 2 round 5).
  it('spots an edit that only changes the words', () => {
    for (const text of [
      'No left hand circle should say, Bar Charts with Colors, "Just Because"',
      "Fix the punctuation. It should be Bar Charts not Bar Chart's",
      'Update distracted boyfriend to have text like this.\n\nMe charting parts-to-whole\nPie chart\nPie chart with hole in center',
      'Maybe we go with \nMe charting parts-to-whole\nPie Chart\nDonut Chart',
      'Change the text to: Ship it',
    ]) {
      expect(looksLikeNewWords(text), text).toBe(true)
    }
  })
  it('leaves picture changes alone', () => {
    for (const text of [
      'Make the angle and camera position more true to the original meme. Keep the same number of people and couples though.',
      'Remove the third couple, make everyones height appropriate',
      'Just take this image but make it a human.',
      'Make the arrows orange and label the y-axis in percent',
      'Make the text bigger and move the caption left',
      'In other words, simpler colours',
      '',
    ]) {
      expect(looksLikeNewWords(text), text).toBe(false)
    }
  })
})

describe('judgeCannotSee', () => {
  it('is true only on the Claude subscription without a ChatGPT judge', () => {
    expect(judgeCannotSee('subscription', false, 'auto')).toBe(true)
    expect(judgeCannotSee('subscription', true, 'claude')).toBe(true)
    expect(judgeCannotSee('subscription', true, 'auto')).toBe(false)
    expect(judgeCannotSee('api', false, 'auto')).toBe(false)
    // Gemini cannot see pictures; a ChatGPT guest judge can.
    expect(judgeCannotSee('subscription', true, 'gemini')).toBe(true)
    expect(judgeCannotSee('subscription', true, 'gemini', ['codex'])).toBe(false)
    expect(judgeCannotSee('subscription', true, 'claude', ['codex'])).toBe(false)
  })
})
