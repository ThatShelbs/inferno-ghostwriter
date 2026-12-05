/**
 * Helpers for the Source dialog: an image's own palette, and the form view of a diagram or chart (the same JSON the
 * Source tab shows, as fields). Everything here is pure; the server validates whatever is applied.
 */

const HEX = /^#(?:[0-9a-f]{6}|[0-9a-f]{3})$/i

/** Colors as the author typed them ("#0b3954, #087e8b #bfd7ea") -> a list, or why it cannot be used. */
export function parsePalette(text: string): { colors: string[]; error: string | null } {
  const parts = text
    .split(/[\s,;]+/)
    .map((p) => p.trim())
    .filter(Boolean)
  const bad = parts.find((p) => !HEX.test(p))
  if (bad) return { colors: [], error: `“${bad}” is not a hex color like #f98e09.` }
  const colors = [...new Set(parts.map(normalizeHex))]
  if (colors.length > 0 && (colors.length < 3 || colors.length > 8)) return { colors, error: 'Use 3 to 8 colors, or none for the post’s own.' }
  return { colors, error: null }
}

function normalizeHex(color: string): string {
  const value = color.toLowerCase()
  return value.length === 4 ? `#${[...value.slice(1)].map((c) => c + c).join('')}` : value
}

export const sameColors = (a: readonly string[], b: readonly string[]) => a.length === b.length && a.every((c, i) => c === b[i])

type Path = (string | number)[]

/** One value in a diagram the author can change in the form: a label, a note, a number. */
export interface Leaf {
  path: Path
  label: string
  value: string | number
}

/** Parse the source as a JSON object, or null while it is not one (the Source tab then says why). */
export function parseObject(text: string): Record<string, unknown> | null {
  try {
    const data: unknown = JSON.parse(text)
    return data !== null && typeof data === 'object' && !Array.isArray(data) ? (data as Record<string, unknown>) : null
  } catch {
    return null
  }
}

/** Why the text is not JSON yet ("" when it is), in the parser's own words. */
export function jsonProblem(text: string): string {
  try {
    JSON.parse(text)
    return ''
  } catch (error) {
    return error instanceof Error ? error.message : 'Not valid JSON.'
  }
}

/** Keys that say how a diagram is built, not what it says: changed in the Source tab, not the form. */
const STRUCTURE = new Set(['template', 'glyph', 'icon', 'kind', 'type', 'id'])

const words = (key: string) => key.replaceAll('_', ' ')

function pathLabel(path: Path): string {
  const parts: string[] = []
  for (const part of path) {
    if (typeof part === 'number') parts[parts.length - 1] = `${parts[parts.length - 1] ?? 'item'} ${part + 1}`
    else parts.push(words(part))
  }
  return parts.join(' · ')
}

/** Every text and number in a diagram, in reading order, with where it sits ("items 2 · label"). */
export function leaves(value: unknown, path: Path = []): Leaf[] {
  if (typeof value === 'string' || typeof value === 'number') {
    const key = path[path.length - 1]
    return typeof key === 'string' && STRUCTURE.has(key) ? [] : [{ path, label: pathLabel(path), value }]
  }
  if (Array.isArray(value)) return value.flatMap((item, i) => leaves(item, [...path, i]))
  if (value !== null && typeof value === 'object') return Object.entries(value).flatMap(([key, item]) => leaves(item, [...path, key]))
  return []
}

/** A copy of `root` with the value at `path` replaced. */
export function setAt<T>(root: T, path: Path, value: unknown): T {
  if (path.length === 0) return value as T
  const [head, ...rest] = path
  if (Array.isArray(root)) {
    const copy = [...root] as unknown[]
    copy[head as number] = setAt(copy[head as number], rest, value)
    return copy as T
  }
  const source = (root ?? {}) as Record<string, unknown>
  return { ...source, [head]: setAt(source[head as string], rest, value) } as T
}

export function getAt(root: unknown, path: Path): unknown {
  return path.reduce<unknown>((node, key) => (node !== null && typeof node === 'object' ? (node as Record<string | number, unknown>)[key] : undefined), root)
}

type Cell = string | number | boolean | null

/** What the chart form edits: its titles and its inline data rows. */
export interface ChartForm {
  title: string
  subtitle: string | null
  /** Axis titles of a single-view chart (null when the chart has no such axis to title). */
  x: string | null
  y: string | null
  columns: string[]
  rows: Record<string, Cell>[]
}

const isRow = (row: unknown): row is Record<string, Cell> =>
  row !== null &&
  typeof row === 'object' &&
  !Array.isArray(row) &&
  Object.values(row).every((v) => v === null || ['string', 'number', 'boolean'].includes(typeof v))

function axisTitle(spec: Record<string, unknown>, axis: 'x' | 'y'): string | null {
  const channel = getAt(spec, ['encoding', axis])
  if (channel === null || typeof channel !== 'object') return null
  const { title, field } = channel as { title?: unknown; field?: unknown }
  return typeof title === 'string' ? title : typeof field === 'string' ? field : ''
}

/** The chart's titles and data as form fields. */
export function chartForm(spec: Record<string, unknown>): ChartForm {
  const title = spec.title
  const titled = title !== null && typeof title === 'object' ? (title as { text?: unknown; subtitle?: unknown }) : null
  const values = getAt(spec, ['data', 'values'])
  const rows = Array.isArray(values) && values.every(isRow) ? values : []
  const subtitle = titled && typeof titled.subtitle === 'string' ? titled.subtitle : null
  return {
    title: titled ? String(titled.text ?? '') : typeof title === 'string' ? title : '',
    subtitle,
    x: axisTitle(spec, 'x'),
    y: axisTitle(spec, 'y'),
    columns: [...new Set(rows.flatMap((row) => Object.keys(row)))],
    rows,
  }
}

/** The chart spec with one form field changed. */
export function setChartField(spec: Record<string, unknown>, field: 'title' | 'subtitle' | 'x' | 'y', value: string): Record<string, unknown> {
  if (field === 'x' || field === 'y') return setAt(spec, ['encoding', field, 'title'], value)
  const titled = spec.title !== null && typeof spec.title === 'object'
  if (field === 'subtitle') return setAt(spec, ['title', 'subtitle'], value)
  return titled ? setAt(spec, ['title', 'text'], value) : { ...spec, title: value }
}

/**
 * The chart spec with one data cell changed. A number column stays numeric: what was typed is kept as a number when it
 * is one and the cell (or, while it is being retyped, any other row of its column) holds numbers.
 */
export function setChartCell(spec: Record<string, unknown>, row: number, column: string, typed: string): Record<string, unknown> {
  const values = getAt(spec, ['data', 'values'])
  const numeric = Array.isArray(values) && values.some((other) => typeof getAt(other, [column]) === 'number')
  const number = typedNumber(typed)
  return setAt(spec, ['data', 'values', row, column], numeric && typeof number === 'number' ? number : typed)
}

/** A typed number field: a number when it is one, else the text (the server then says what is wrong). */
export function typedNumber(typed: string): string | number {
  const number = typed.trim() === '' ? Number.NaN : Number(typed)
  return Number.isNaN(number) ? typed : number
}

export const pretty = (value: unknown) => JSON.stringify(value, null, 2)
