import { describe, expect, it } from 'vitest'

import { nextIndex, pasteSteps, stepHint, stepLabel, type PasteImage } from './pasteSteps'

const image = (number: number, caption: string): PasteImage => ({
  slot_id: `img${number}`,
  number,
  total: 3,
  label: 'Chart',
  caption,
  marker: `[Image ${number} of 3: paste it here]`,
  png_url: `/api/projects/1/export/medium/images/img${number}.png`,
})

describe('pasteSteps', () => {
  it('alternates pictures and captions, skipping empty captions', () => {
    const steps = pasteSteps([image(1, 'One'), image(2, '  '), image(3, 'Three')])
    expect(steps.map((s) => `${s.kind}${s.image.number}`)).toEqual(['image1', 'caption1', 'image2', 'image3', 'caption3'])
    expect(nextIndex(steps, 3)).toBe(4)
    expect(nextIndex(steps, 4)).toBe(-1)
  })

  it('names the step and where to paste it', () => {
    const [picture, caption] = pasteSteps([image(2, 'Two')])
    expect(stepLabel(picture)).toBe('Copy image 2 of 3')
    expect(stepLabel(caption)).toBe('Copy caption 2')
    expect(stepHint(picture, 'medium')).toContain('[Image 2 of 3: paste it here]')
    expect(stepHint(caption, 'medium')).toContain('Type caption for image')
    expect(stepHint(picture, 'substack')).toContain('where image 2 goes')
  })
})
