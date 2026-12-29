import { describe, expect, it } from 'vitest'

import { changeName } from './history'

describe('changeName', () => {
  it.each([
    [{ kind: 'edit', label: 'Before your edit' }, 'your edit'],
    [{ kind: 'image', label: 'Before removing an image (Diagram)' }, 'removing an image (Diagram)'],
    [{ kind: 'title', label: 'Title: Bars Forever' }, 'Title: Bars Forever'],
    [{ kind: 'tweak', label: 'Shorter intro' }, '“Shorter intro”'],
    [{ kind: 'generate', label: 'Regenerate post' }, 'regenerating the post'],
    [{ kind: 'restore', label: 'Before restoring: Shorter intro' }, 'going back to an earlier version'],
    [{ kind: 'section', label: '' }, 'a section change'],
    [{ kind: 'new-kind', label: '' }, 'the last change'],
  ])('names %o', (step, name) => {
    expect(changeName(step)).toBe(name)
  })
})
