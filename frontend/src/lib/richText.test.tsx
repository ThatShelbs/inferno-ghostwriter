import { render } from '@testing-library/react'
import { describe, expect, it } from 'vitest'

import { Markdown } from '../components/Article'
import { openText, replaceStretch, rewriteHeader } from './richText'

const POST = `

## Why __bars__ win

Humans compare *lengths* better than angles, so **bars** win. See [the study](https://example.com/a_(b) "Study") or https://example.com/plain.
A second source line with \`code\` in it.

* First point
* Second point with **weight**
    * Nested, four spaces
* Third

1. One
1. Also one

> A quote
>
> in two parts

Escaped 5 \\* 3 stays as it is.

\`\`\`python
print("pie")   # spaces kept
\`\`\`

| a | b |
|---|---|
| 1 | 2 |

[ref]: https://example.com/ref

- [x] done
- [ ] open

Last line, with a break\\
right here. [Linked][ref]

`

function open(text: string) {
  // In an element of its own, as in the app: React then removes the whole of it, whatever editing did inside.
  const view = render(
    <div>
      <Markdown tagged>{text}</Markdown>
    </div>,
  )
  const container = view.container.firstElementChild as HTMLElement
  const editor = openText(container, text)
  const find = (needle: string) => [...container.children].find((c) => c.textContent?.includes(needle)) as HTMLElement
  return { container, editor, find }
}

/** Change one text node the way typing would. */
function type(el: HTMLElement, from: string, to: string) {
  const walker = document.createTreeWalker(el, NodeFilter.SHOW_TEXT)
  while (walker.nextNode()) {
    const node = walker.currentNode
    if (node.nodeValue?.includes(from)) {
      node.nodeValue = node.nodeValue.replace(from, to)
      return
    }
  }
  throw new Error(`"${from}" is not in the element`)
}

describe('openText', () => {
  it('gives an untouched text back to the letter', () => {
    expect(open(POST).editor.read()).toBe(POST)
  })

  it.each([
    ['Humans', 'People'],
    ['bars', 'columns'],
    ['Second point', 'Another point'],
    ['Nested', 'Deeper'],
    ['Also one', 'Still one'],
    ['in two parts', 'in two halves'],
    ['open', 'to do'],
  ])('changes only the words that were changed: %s', (from, to) => {
    const { container, editor } = open(POST)
    type(container, from, to)
    expect(editor.read()).toBe(POST.replace(from, to))
  })

  it('only offers the Markdown of what it cannot write back exactly', () => {
    const { container, editor, find } = open(POST)
    const locked = [...container.children].filter((c) => c.hasAttribute('data-lock')).map((c) => c.textContent?.trim().slice(0, 12))
    expect(locked).toEqual(['Escaped 5 * ', 'print("pie")', expect.stringContaining('a'), 'Last line, w'])
    expect(editor.openSource(find('Humans'))).toBeNull()

    const area = editor.openSource(find('print').querySelector('code')!)!
    expect(area.value).toBe('```python\nprint("pie")   # spaces kept\n```')
    expect(editor.read()).toBe(POST)
    area.value = area.value.replace('pie', 'bar')
    expect(editor.read()).toBe(POST.replace('print("pie")', 'print("bar")'))
  })

  it('writes new paragraphs, splits and marks the way a browser leaves them', () => {
    const text = 'One two three.\n\nLast.\n'
    const { container, editor } = open(text)
    // Enter in the middle: the browser copies the tags to the second half. Then bold in two pieces, and a stray span.
    const second = container.children[0].cloneNode() as HTMLElement
    container.children[0].textContent = 'One'
    second.innerHTML = '<b>two </b><b>three</b><span style="color: red">.&nbsp;Four</span><br>'
    container.children[0].after(second)
    const empty = document.createElement('p')
    empty.innerHTML = '<br>'
    second.after(empty)
    expect(editor.read()).toBe('One\n\n**two three**. Four\n\nLast.\n')
  })

  it('keeps the space after a linked word out of the link', () => {
    const { container, editor } = open('One two three.\n')
    container.children[0].innerHTML = 'One <a href="https://example.com">two </a>three.'
    expect(editor.read()).toBe('One [two](https://example.com) three.\n')
  })

  it('keeps link definitions when the blocks around them are deleted', () => {
    const { container, editor } = open('A.\n\n[x]: https://example.com\n\nB.\n')
    container.children[0].remove()
    expect(editor.read()).toBe('B.\n\n[x]: https://example.com\n')
  })

  it('separates a heading that became text from what follows it', () => {
    const { container, editor } = open('## Head\nText.\n')
    const p = document.createElement('p')
    p.textContent = 'Head'
    container.children[0].replaceWith(p)
    expect(editor.read()).toBe('Head\n\nText.\n')
  })

  it('leaves out what was emptied, and takes text typed straight into the root', () => {
    const { container, editor } = open('A.\n\nB.\n')
    container.replaceChildren('Fresh start')
    expect(editor.read()).toBe('Fresh start\n')
  })
})

describe('rewriteHeader', () => {
  const header = '# Old title\n\n*A subtitle.*\n'
  it('changes the title and the subtitle on their own lines', () => {
    expect(rewriteHeader(header, { title: 'New\ntitle ', subtitle: 'A subtitle.' })).toBe('# New title\n\n*A subtitle.*\n')
    expect(rewriteHeader(header, { title: 'Old title', subtitle: 'Better.' })).toBe('# Old title\n\n*Better.*\n')
  })
  it('keeps the title when it was emptied, and drops an emptied subtitle', () => {
    expect(rewriteHeader(header, { title: ' ', subtitle: '' })).toBe('# Old title\n\n')
    expect(rewriteHeader('# Only\n\n', { title: 'Mine', subtitle: null })).toBe('# Mine\n\n')
  })
})

describe('replaceStretch', () => {
  const base = 'A one.\n\nB two.'
  const range = { start: 8, end: 14 }
  it('finds the stretch again when the post changed elsewhere', () => {
    expect(replaceStretch(base, base, range, 'B 2.')).toBe('A one.\n\nB 2.')
    expect(replaceStretch('A was longer.\n\nB two.', base, range, 'B 2.')).toBe('A was longer.\n\nB 2.')
  })
  it('gives up when the stretch itself changed or is no longer unique', () => {
    expect(replaceStretch('A one.\n\nB three.', base, range, 'B 2.')).toBeNull()
    expect(replaceStretch('B two.\n\nB two.', base, range, 'B 2.')).toBeNull()
  })
})
