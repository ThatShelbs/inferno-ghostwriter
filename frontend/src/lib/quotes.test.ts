import { describe, expect, it } from 'vitest'

import { quoteInPost } from './quotes'

describe('quoteInPost', () => {
  const post = 'Start. **Use `pandas` for [the docs](https://x.dev/a_b)** today. End\nof it.'

  it('finds a quote whose bold, code and link markup was taken out', () => {
    expect(quoteInPost(post, 'Use pandas for the docs today.')).toBe(true)
    expect(quoteInPost(post, 'End of it.')).toBe(true)
  })

  it('says no when the passage changed', () => {
    expect(quoteInPost(post, 'Use polars for the docs today.')).toBe(false)
  })
})
