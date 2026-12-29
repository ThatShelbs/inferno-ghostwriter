/**
 * Editing a post in the preview: rendered text is made editable in place, and read back as Markdown.
 *
 * Every block that was not touched keeps its exact Markdown. A changed block is written again in the way it was written
 * before (its bullet, its emphasis marks, its indent). A block this file could not write back exactly as it was (code,
 * tables, escapes, raw HTML) is never edited as rich text: clicking it opens its Markdown right there instead.
 */

// -- tagging the rendered blocks ---------------------------------------------------------

interface HastNode {
  type: string
  tagName?: string
  value?: string
  properties?: Record<string, unknown>
  children?: HastNode[]
  position?: { start: { offset?: number }; end: { offset?: number } }
}

/** A rehype plugin: every top-level block says which slice of the Markdown it was rendered from. */
export function tagBlocks() {
  return (tree: HastNode) => {
    tree.children = (tree.children ?? []).map((node) => {
      if (node.type === 'text') return node
      const start = node.position?.start.offset
      const end = node.position?.end.offset
      const raw = node.type !== 'element'
      const block: HastNode = raw
        ? { type: 'element', tagName: 'div', properties: { dataLock: '' }, children: [{ type: 'text', value: node.value ?? '' }] }
        : node
      const range = start === undefined || end === undefined ? { dataSkip: '' } : { dataS: String(start), dataE: String(end) }
      block.properties = { ...block.properties, ...range }
      return block
    })
  }
}

// -- writing Markdown --------------------------------------------------------------------

interface Style {
  em: '*' | '_'
  strong: '**' | '__'
  /** How a line break inside a paragraph is written. */
  br: string
  bullet: string
  /** What follows a list number: "1." or "1)". */
  delimiter: string
  /** Spaces between a bullet or number and its text. */
  pad: number
  /** Indent of what continues a list item (null = the width of its marker). */
  indent: number | null
  /** Every numbered item is written "1." */
  sameNumber: boolean
  /** A link whose text is its address. */
  bareLink: 'bare' | 'angle' | 'full'
  rule: string
  /** The block uses non-breaking spaces on purpose. */
  keepNbsp: boolean
}

const PLAIN: Style = {
  em: '*',
  strong: '**',
  br: '  ',
  bullet: '-',
  delimiter: '.',
  pad: 1,
  indent: null,
  sameNumber: false,
  bareLink: 'bare',
  rule: '---',
  keepNbsp: false,
}

const BREAK = '\u0000'
const BLOCK_TAGS = new Set(['P', 'DIV', 'H1', 'H2', 'H3', 'H4', 'H5', 'H6', 'UL', 'OL', 'LI', 'BLOCKQUOTE', 'HR', 'PRE', 'TABLE', 'SECTION'])
const MARKS: Record<string, 'strong' | 'em' | 'del' | 'code'> = {
  STRONG: 'strong',
  B: 'strong',
  EM: 'em',
  I: 'em',
  DEL: 'del',
  S: 'del',
  STRIKE: 'del',
  CODE: 'code',
}

const isElement = (node: Node | undefined): node is HTMLElement => node?.nodeType === 1
const isBlock = (node: Node): node is HTMLElement => isElement(node) && BLOCK_TAGS.has(node.tagName)

function wrapMark(text: string, marker: string): string {
  // Marks hug the words: a space inside them would switch them off.
  const [, before, core, after] = /^([\s\0]*)([\s\S]*?)([\s\0]*)$/.exec(text)!
  return core ? before + marker + core + marker + after : text
}

function codeSpan(text: string): string {
  if (!text) return ''
  if (!text.includes('`')) return `\`${text}\``
  const pad = text.startsWith('`') || text.endsWith('`') ? ' ' : ''
  return `\`\`${pad}${text}${pad}\`\``
}

function link(el: HTMLElement, style: Style): string {
  const text = inline([...el.childNodes], style)
  const href = el.getAttribute('href') ?? ''
  if (!href || !text.trim()) return text
  const title = el.getAttribute('title')
  if (!title && text === href && style.bareLink !== 'full') return style.bareLink === 'bare' ? href : `<${href}>`
  const open = (href.match(/\(/g) ?? []).length
  const close = (href.match(/\)/g) ?? []).length
  const target = /\s/.test(href) || open !== close ? `<${href}>` : href
  // Double-clicking a word also picks up the space after it, which does not belong in the link.
  const [, before, words, after] = /^(\s*)([\s\S]*?)(\s*)$/.exec(text)!
  return `${before}[${words}](${target}${title ? ` "${title}"` : ''})${after}`
}

/** Text, links and marks inside one block. Unknown wrappers (a browser's own `span`) are looked through. */
function inline(nodes: Node[], style: Style): string {
  let out = ''
  for (let i = 0; i < nodes.length; i++) {
    const node = nodes[i]
    if (node.nodeType === 3) {
      out += style.keepNbsp ? (node.nodeValue ?? '') : (node.nodeValue ?? '').replace(/\u00a0/g, ' ')
      continue
    }
    if (!isElement(node)) continue
    const mark = MARKS[node.tagName]
    if (mark) {
      // Browsers split one bold run into several; written apart, their marks would clash.
      const children = [...node.childNodes]
      while (isElement(nodes[i + 1]) && MARKS[(nodes[i + 1] as HTMLElement).tagName] === mark) children.push(...nodes[++i].childNodes)
      if (mark === 'code') {
        out += codeSpan(
          children
            .map((c) => c.textContent ?? '')
            .join('')
            .replace(/\u00a0/g, ' '),
        )
        continue
      }
      const text = inline(children, style)
      let marker = mark === 'strong' ? style.strong : mark === 'em' ? style.em : '~~'
      // Underscores do nothing in the middle of a word.
      if (marker.startsWith('_') && (/\w$/.test(out) || /^\w/.test(nodes[i + 1]?.textContent ?? ''))) marker = marker.replace(/_/g, '*')
      out += wrapMark(text, marker)
    } else if (node.tagName === 'A') out += link(node, style)
    else if (node.tagName === 'BR') out += BREAK
    else if (node.tagName === 'INPUT') out += (node as HTMLInputElement).checked ? '[x]' : '[ ]'
    else out += inline([...node.childNodes], style)
  }
  return out
}

/** One paragraph's worth of inline text: breaks written out, the browser's trailing placeholder break dropped. */
function paragraph(nodes: Node[], style: Style): string {
  return inline(nodes, style)
    .replace(/^[\s\0]+|[\s\0]+$/g, '')
    .replace(/[ \t]*\0\n?/g, `${style.br}\n`)
}

function list(el: HTMLElement, style: Style): string {
  const ordered = el.tagName === 'OL'
  const first = Number(el.getAttribute('start') ?? 1)
  const items = ([...el.children] as HTMLElement[]).filter((c) => c.tagName === 'LI')
  // Loose list: its items hold paragraphs, and blank lines stand between them.
  const loose = items.some((li) => [...li.children].some((c) => c.tagName === 'P'))
  return items
    .map((li, i) => {
      const marker = ordered ? `${style.sameNumber ? first : first + i}${style.delimiter}` : style.bullet
      const lead = marker + ' '.repeat(style.pad)
      const indent = ' '.repeat(style.indent ?? lead.length)
      const text = blocks(li, style).join(loose ? '\n\n' : '\n')
      return (lead + text.replace(/\n(?!\n|$)/g, `\n${indent}`)).trimEnd()
    })
    .join(loose ? '\n\n' : '\n')
}

/** The Markdown box a block was swapped for, if it was (its text is not part of the HTML). */
const sourceBox = (el: Element) => el.querySelector<HTMLTextAreaElement>(':scope > textarea')

function block(el: HTMLElement, style: Style): string {
  const area = sourceBox(el)
  if (area) return area.value.replace(/^(?:[ \t]*\n)+|\s+$/g, '')
  switch (el.tagName) {
    case 'H1':
    case 'H2':
    case 'H3':
    case 'H4':
    case 'H5':
    case 'H6': {
      const text = paragraph([...el.childNodes], style).replace(/\s*\n\s*/g, ' ')
      return text && `${'#'.repeat(Number(el.tagName[1]))} ${text}`
    }
    case 'UL':
    case 'OL':
      return list(el, style)
    case 'BLOCKQUOTE':
      return blocks(el, style)
        .join('\n\n')
        .split('\n')
        .map((line) => (line ? `> ${line}` : '>'))
        .join('\n')
    case 'HR':
      return style.rule
    case 'P':
      return paragraph([...el.childNodes], style)
    default:
      return blocks(el, style).join('\n\n')
  }
}

/** The blocks inside a quote, a list item or a wrapper; loose text between them counts as a paragraph. */
function blocks(el: HTMLElement, style: Style): string[] {
  const out: string[] = []
  let run: Node[] = []
  const flush = () => {
    out.push(paragraph(run, style))
    run = []
  }
  for (const node of [...el.childNodes]) {
    if (isBlock(node)) {
      flush()
      out.push(block(node, style))
    } else run.push(node)
  }
  flush()
  return out.filter(Boolean)
}

// -- how a block was written -------------------------------------------------------------

/** The style that writes this block back exactly as it is in the source, or null when there is none. */
function styleOf(el: HTMLElement, source: string): Style | null {
  if (el.tagName === 'PRE' || el.tagName === 'TABLE' || el.hasAttribute('data-lock') || sourceBox(el)) return null
  const item = /^[ \t]*(?:([-*+])|\d+([.)]))( +)/.exec(source)
  const numbers = [...source.matchAll(/^(\d+)[.)] /gm)].map((m) => m[1])
  const base: Style = {
    ...PLAIN,
    bullet: item?.[1] ?? /^\s*([-*+]) /m.exec(source)?.[1] ?? PLAIN.bullet,
    delimiter: item?.[2] ?? PLAIN.delimiter,
    pad: item?.[3].length ?? 1,
    sameNumber: numbers.length > 1 && numbers[0] === numbers[1],
    rule: el.tagName === 'HR' ? source : PLAIN.rule,
    keepNbsp: source.includes('\u00a0'),
  }
  const ems = source.includes('_') ? (['*', '_'] as const) : (['*'] as const)
  const strongs = source.includes('__') ? (['**', '__'] as const) : (['**'] as const)
  const breaks = el.querySelector('br') ? ['  ', '\\'] : ['  ']
  const indents = /\n[ \t]/.test(source) ? [null, 2, 3, 4] : [null]
  const links = el.querySelector('a') ? (['bare', 'angle', 'full'] as const) : (['bare'] as const)
  for (const em of ems)
    for (const strong of strongs)
      for (const br of breaks)
        for (const indent of indents)
          for (const bareLink of links) {
            const style = { ...base, em, strong, br, indent, bareLink }
            if (block(el, style) === source) return style
          }
  return null
}

// -- one stretch of text being edited ----------------------------------------------------

interface Original {
  index: number
  source: string
  html: string
  tag: string
  style: Style | null
}

export interface OpenText {
  /** The text as it reads now, as Markdown. */
  read: () => string
  /** Swap a block that is not editable as rich text for a box with its Markdown; null when `el` is not in one. */
  openSource: (el: Element) => HTMLTextAreaElement | null
}

const sameHtml = (html: string) => html.replace(/&nbsp;|\u00a0/g, ' ')

/** Start editing the blocks under `root`, which were rendered (with `tagBlocks`) from `text`. */
export function openText(root: HTMLElement, text: string): OpenText {
  const originals = new Map<string, Original>()
  const ranges: { start: number; end: number }[] = []
  for (const el of [...root.children] as HTMLElement[]) {
    const [key, end] = [el.dataset.s, el.dataset.e]
    if (key === undefined || end === undefined) {
      el.contentEditable = 'false'
      continue
    }
    const source = text.slice(Number(key), Number(end))
    const style = styleOf(el, source)
    if (!style) {
      el.setAttribute('data-lock', '')
      el.contentEditable = 'false'
    }
    originals.set(key, { index: ranges.length, source, html: sameHtml(el.outerHTML), tag: el.tagName, style })
    ranges.push({ start: Number(key), end: Number(end) })
  }
  const gaps = ranges.slice(1).map((range, i) => text.slice(ranges[i].end, range.start))

  const read = () => {
    const parts: { text: string; index: number | null; sameKind: boolean }[] = []
    const used = new Set<string>()
    let run: Node[] = []
    const add = (value: string, index: number | null = null, sameKind = false) => value && parts.push({ text: value, index, sameKind })
    const flush = () => {
      add(paragraph(run, PLAIN))
      run = []
    }
    for (const node of [...root.childNodes]) {
      if (!isBlock(node)) {
        run.push(node)
        continue
      }
      flush()
      if (node.hasAttribute('data-skip')) continue
      const key = node.dataset.s ?? ''
      // Enter splits a block in two and copies its tags: only the first one is the block it was.
      const original = used.has(key) ? undefined : originals.get(key)
      const untouched = original && !sourceBox(node) && sameHtml(node.outerHTML) === original.html
      const value = untouched ? original.source : block(node, originals.get(key)?.style ?? PLAIN)
      if (value && original) used.add(key)
      add(value, value && original ? original.index : null, node.tagName === original?.tag)
    }
    flush()

    if (!ranges.length) return parts.map((p) => p.text).join('\n\n') || text
    const kept = new Set<number>()
    let out = text.slice(0, ranges[0].start)
    parts.forEach((part, i) => {
      const before = parts[i - 1]
      if (before) {
        const gap = before.index !== null && part.index === before.index + 1 ? gaps[before.index] : null
        // A heading with its text right under it keeps doing so, unless one of them became something else.
        if (gap !== null && (/\n[ \t]*\n/.test(gap) || (before.sameKind && part.sameKind))) {
          out += gap
          kept.add(before.index!)
        } else out += '\n\n'
      }
      out += part.text
    })
    // What stands between blocks without being shown (link definitions) stays, even when its neighbours are gone.
    gaps.forEach((gap, i) => {
      if (gap.trim() && !kept.has(i)) out += `\n\n${gap.trim()}`
    })
    return out + text.slice(ranges[ranges.length - 1].end)
  }

  const openSource = (target: Element) => {
    const el = [...root.children].find((child) => child.contains(target)) as HTMLElement | undefined
    const original = el && originals.get(el.dataset.s ?? '')
    if (!el || !original || original.style) return null
    const existing = sourceBox(el)
    if (existing) return existing
    const box = document.createElement('div')
    box.dataset.s = el.dataset.s
    box.dataset.e = el.dataset.e
    box.setAttribute('data-lock', '')
    box.contentEditable = 'false'
    box.className = 'source-box'
    const area = document.createElement('textarea')
    area.value = original.source
    area.spellcheck = false
    area.setAttribute('aria-label', 'Markdown of this block')
    const fit = () => (area.rows = Math.max(2, area.value.split('\n').length))
    fit()
    area.addEventListener('input', fit)
    box.append(area)
    el.replaceWith(box)
    return area
  }

  return { read, openSource }
}

// -- the title and subtitle --------------------------------------------------------------

/** The top of a post with a new title and subtitle; an empty title keeps the old one, an empty subtitle goes. */
export function rewriteHeader(header: string, next: { title: string; subtitle: string | null }): string {
  const clean = (text: string) => text.replace(/\s+/g, ' ').trim()
  const lines = header.split('\n')
  const at = lines.findIndex((line) => line.startsWith('# '))
  if (at < 0) return header
  const title = clean(next.title)
  if (title && title !== lines[at].slice(2).trim()) lines[at] = `# ${title}`
  const sub = lines.findIndex((line, i) => i > at && line.trim())
  if (sub > 0 && next.subtitle !== null) {
    const old = lines[sub].trim()
    const subtitle = clean(next.subtitle)
    if (!subtitle) lines.splice(sub, 1)
    else if (subtitle !== old.slice(1, -1).trim()) lines[sub] = old[0] + subtitle + old[0]
  }
  return lines.join('\n')
}

/** Put an edited stretch back into the post, which may have changed elsewhere meanwhile; null when it is gone or unclear. */
export function replaceStretch(current: string, base: string, range: { start: number; end: number }, text: string): string | null {
  const old = base.slice(range.start, range.end)
  if (current === base) return base.slice(0, range.start) + text + base.slice(range.end)
  const at = current.indexOf(old)
  if (!old.trim() || at < 0 || current.indexOf(old, at + 1) >= 0) return null
  return current.slice(0, at) + text + current.slice(at + old.length)
}
