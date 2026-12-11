/** From a repo: the styles, what a scan found, and the request that makes a post or a series from it. */

import type { Dials, RepoDatasetOut, RepoFigureOut, RepoScanOut, RepoStartIn, RepoStyleOut } from '../api/types.gen'

export type RepoStyleId = RepoStyleOut['id']

/** Shown until the server's list arrives (the server is the source of truth: `repos/styles.py`). */
export const FALLBACK_STYLES: RepoStyleOut[] = [
  {
    id: 'intro',
    label: 'Introduce the repo',
    hint: 'One post: what it is, who made it, what it is for, and how it differs from similar projects.',
    makes: 'post',
    compare: true,
  },
  {
    id: 'package_course',
    label: 'A course on a package',
    hint: 'A series that climbs from 101 to advanced use of an existing library, each part on its own slice of it.',
    makes: 'series',
    compare: false,
  },
  {
    id: 'course_repo',
    label: 'A series from my course notebooks',
    hint: "One part per notebook, in the notebooks' order, using their figures and data (with an optional Part 0 intro).",
    makes: 'series',
    compare: false,
  },
  {
    id: 'build_story',
    label: 'How I built it',
    hint: 'The story of building it (with Claude Code, Codex or by hand): the decisions, the dead ends, the result.',
    makes: 'post',
    compare: false,
  },
]

export const MAX_NOTEBOOKS = 10

/** A public GitHub address or a folder path (the server checks it properly). */
export function looksLikeRepo(ref: string): boolean {
  const value = ref.trim()
  if (!value) return false
  if (/^(https?:\/\/)?(www\.)?github\.com\/[^/\s]+\/[^/\s]+/i.test(value)) return true
  return /^([a-z]:[\\/]|\\\\|\/|~[\\/]|\.{1,2}[\\/])/i.test(value)
}

/** Move one item of a list up (-1) or down (+1); unchanged at the ends. */
export function move<T>(list: T[], index: number, step: -1 | 1): T[] {
  const target = index + step
  if (index < 0 || index >= list.length || target < 0 || target >= list.length) return list
  const next = [...list]
  const [moved] = next.splice(index, 1)
  next.splice(target, 0, moved as T)
  return next
}

/** Figures grouped by the notebook that made or shows them (`''` = the whole repository), in the notebooks' order. */
export function figuresByNotebook(scan: RepoScanOut): [string, RepoFigureOut[]][] {
  const groups = new Map<string, RepoFigureOut[]>()
  for (const notebook of scan.notebooks) groups.set(notebook.path, [])
  for (const figure of scan.figures) {
    const notebook = figure.notebook ?? ''
    const key = groups.has(notebook) ? notebook : ''
    groups.set(key, [...(groups.get(key) ?? []), figure])
  }
  return [...groups.entries()].filter(([, figures]) => figures.length > 0)
}

const DATA_KINDS: Record<RepoDatasetOut['kind'], string> = {
  package_loader: 'Package dataset',
  synthetic: 'Synthetic',
  flat_file: 'File',
  download: 'Downloaded',
}

export function datasetLabel(dataset: RepoDatasetOut): string {
  const size = dataset.size_bytes ? ` · ${formatBytes(dataset.size_bytes)}` : ''
  const rows = dataset.rows ? ` · ${dataset.rows.toLocaleString()} rows` : ''
  const kind = DATA_KINDS[dataset.kind]
  const name = dataset.name.toLowerCase().startsWith(kind.toLowerCase()) ? dataset.name : `${kind}: ${dataset.name}`
  return `${name}${rows}${size}`
}

/** How a notebook's row names the data it uses: a file by its name, generated data as "synthetic". */
export function notebookData(ids: string[], datasets: RepoDatasetOut[]): string[] {
  return ids.map((id) => {
    const dataset = datasets.find((d) => d.id === id)
    if (!dataset) return notebookName(id)
    if (dataset.kind === 'synthetic') return 'synthetic'
    return dataset.kind === 'flat_file' ? notebookName(dataset.name) : dataset.name
  })
}

export function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(0)} KB`
  return `${(bytes / 1024 / 1024).toFixed(1)} MB`
}

/** The notebook's name without its folder. */
export const notebookName = (path: string) => path.split('/').pop() ?? path

export interface RepoChoices {
  style: RepoStyleId
  /** Every notebook in the author's order, with the ones left out. */
  order: string[]
  excluded: string[]
  part0: boolean
  compare: boolean | null
  figuresOff: string[]
  brief: string
  partCount: number
}

/** How many parts a course series would have (Part 0 plus one per included notebook). */
export function coursePartCount(choices: Pick<RepoChoices, 'order' | 'excluded' | 'part0'>): number {
  const included = choices.order.filter((path) => !choices.excluded.includes(path)).length
  return included + (included > 0 && choices.part0 ? 1 : 0)
}

/** The start request. Notebooks are sent only for a course, and only the included ones in the author's order. */
export function startRequest(scan: RepoScanOut, choices: RepoChoices, dials: Dials, personaId?: number): RepoStartIn {
  const course = choices.style === 'course_repo'
  return {
    ref: scan.ref,
    style: choices.style,
    persona_id: personaId ?? null,
    notebooks: course ? choices.order.filter((path) => !choices.excluded.includes(path)).slice(0, MAX_NOTEBOOKS) : null,
    part0: course ? choices.part0 : false,
    compare: choices.compare,
    figures_off: choices.figuresOff,
    brief: choices.brief.trim(),
    part_count: choices.style === 'package_course' ? choices.partCount : null,
    dials,
    generate: true,
  }
}

/** Where to go once it starts: the post (with its job) or the series (with its planning job). */
export function startedPath(out: { project_id?: number | null; series_id?: number | null; job_id?: string | null }): string {
  const job = out.job_id ? `?job=${out.job_id}` : ''
  if (out.project_id) return `/projects/${out.project_id}${job}`
  return `/series/${out.series_id}${job}`
}
