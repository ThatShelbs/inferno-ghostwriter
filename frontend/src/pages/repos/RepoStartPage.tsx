import { ArrowDown, ArrowUp, FolderGit2, ScanSearch } from 'lucide-react'
import { useState } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router'

import { errorText } from '../../api/client'
import { useActivePersona, useRepoScan, useRepoStart, useRepoStyles } from '../../api/hooks'
import type { RepoScanOut } from '../../api/types.gen'
import { PostSettingsFields } from '../../components/PostSettingsFields'
import { Badge, Button, Card, Field, Input, Notice, PageHeader, Slider, Switch, Textarea } from '../../components/ui'
import { cx } from '../../lib/cx'
import {
  coursePartCount,
  datasetLabel,
  FALLBACK_STYLES,
  figuresByNotebook,
  looksLikeRepo,
  MAX_NOTEBOOKS,
  move,
  notebookData,
  notebookName,
  type RepoStyleId,
  startedPath,
  startRequest,
} from '../../lib/repos'
import { MAX_PARTS, MIN_PARTS } from '../../lib/series'
import { buildDials, emptyDials, type DialsState } from '../dials'

/** From a repo: paste a GitHub address or a folder path, see what the scan found (free), then make a post or a series. */
export function RepoStartPage() {
  const navigate = useNavigate()
  const [params] = useSearchParams()
  const { data: persona, isLoading } = useActivePersona()
  const { data: served } = useRepoStyles()
  const styles = served?.length ? served : FALLBACK_STYLES
  const scanRepo = useRepoScan()
  const start = useRepoStart()
  const [ref, setRef] = useState(params.get('ref') ?? '')
  const [scan, setScan] = useState<RepoScanOut | null>(null)
  const [style, setStyle] = useState<RepoStyleId>('intro')
  const [order, setOrder] = useState<string[]>([])
  const [excluded, setExcluded] = useState<string[]>([])
  const [figuresOff, setFiguresOff] = useState<string[]>([])
  const [part0, setPart0] = useState(true)
  const [compare, setCompare] = useState<boolean | null>(null)
  const [brief, setBrief] = useState('')
  const [partCount, setPartCount] = useState(5)
  const [dials, setDials] = useState<DialsState>(emptyDials)

  const ready = !!persona?.voice_profile_version
  const chosen = styles.find((s) => s.id === style) ?? FALLBACK_STYLES[0]
  const course = style === 'course_repo'
  const parts = course ? coursePartCount({ order, excluded, part0 }) : partCount
  const comparing = compare ?? chosen.compare
  const included = order.filter((path) => !excluded.includes(path))
  const tooMany = course && included.length > MAX_NOTEBOOKS
  const canStart = !!scan && ready && !start.isPending && !(course && (included.length === 0 || tooMany))

  const runScan = () =>
    scanRepo.mutate(ref.trim(), {
      onSuccess: (found) => {
        setScan(found)
        setStyle(found.suggested)
        setOrder(found.notebooks.map((n) => n.path))
        setExcluded(found.notebooks.slice(MAX_NOTEBOOKS).map((n) => n.path))
        setFiguresOff([])
        setCompare(null)
      },
    })

  const submit = () => {
    if (!scan) return
    const body = startRequest(scan, { style, order, excluded, part0, compare, figuresOff, brief, partCount }, buildDials(dials), persona?.id)
    start.mutate(body, { onSuccess: (out) => navigate(startedPath(out)) })
  }

  const toggle = (list: string[], set: (next: string[]) => void, value: string) =>
    set(list.includes(value) ? list.filter((v) => v !== value) : [...list, value])

  return (
    <>
      <PageHeader
        title="Start from a repo"
        subtitle="Paste a public GitHub address or a folder on this computer. The scan is free: it reads the files, not a model."
      />
      {!isLoading && !ready && (
        <div className="mb-6">
          <Notice tone="warn" title={persona ? `${persona.name} has no voice profile yet` : 'No persona is turned on'}>
            <Link className="font-semibold underline" to={persona ? `/personas/${persona.id}` : '/welcome'}>
              {persona ? 'Add your writing and generate the voice profile first.' : 'Run the setup guide.'}
            </Link>
          </Notice>
        </div>
      )}
      <div className="grid gap-6 lg:grid-cols-[1fr_22rem]">
        <div className="space-y-6">
          <Card className="space-y-4">
            <form
              className="flex flex-wrap items-end gap-3"
              onSubmit={(e) => {
                e.preventDefault()
                if (looksLikeRepo(ref)) runScan()
              }}
            >
              <div className="min-w-0 flex-1">
                <Field
                  label="Repository"
                  htmlFor="repo-ref"
                  hint="https://github.com/owner/name, or a folder path such as C:\Users\me\code\my-course. Private repos: use the folder."
                >
                  <Input id="repo-ref" value={ref} onChange={(e) => setRef(e.target.value)} placeholder="https://github.com/owner/name" autoFocus />
                </Field>
              </div>
              <Button type="submit" icon={<ScanSearch className="size-4" />} disabled={!looksLikeRepo(ref)} loading={scanRepo.isPending}>
                Scan
              </Button>
            </form>
            {scanRepo.error && <Notice tone="error">{errorText(scanRepo.error)}</Notice>}
            <p className="text-xs text-muted">
              Only public GitHub repositories are read from GitHub, without your GitHub sign-in. Folders are read in place and never changed; secrets,
              dependencies and git-ignored files are skipped.
            </p>
          </Card>

          {scan && (
            <Card className="space-y-5" aria-label="What we found">
              <div>
                <h2 className="text-lg font-semibold">{scan.title || scan.label}</h2>
                <p className="text-sm text-muted">
                  {scan.label}
                  {scan.license && ` · ${scan.license}`}
                  {scan.languages.length > 0 && ` · ${scan.languages.slice(0, 4).join(', ')}`}
                  {` · ${scan.file_count.toLocaleString()} files`}
                  {scan.facts && ` · ${(scan.facts.stars ?? 0).toLocaleString()} stars`}
                </p>
                {scan.about && <p className="mt-2">{scan.about}</p>}
                {scan.agent_files.length > 0 && <p className="mt-2 text-sm text-muted">Agent instructions found: {scan.agent_files.join(', ')}</p>}
              </div>

              {scan.notebooks.length > 0 && (
                <section className="space-y-2" aria-label="Notebooks">
                  <h3 className="font-semibold">Notebooks ({scan.notebooks.length})</h3>
                  <p className="text-sm text-muted">In course order. For a series, each included notebook becomes one part; move them or leave some out.</p>
                  <ol className="space-y-1">
                    {order.map((path, i) => {
                      const book = scan.notebooks.find((n) => n.path === path)
                      const bookFigures = book?.figures ?? []
                      const bookData = notebookData(book?.datasets ?? [], scan.datasets)
                      const off = excluded.includes(path)
                      return (
                        <li key={path} className={cx('flex items-center gap-3 rounded-lg border border-line px-3 py-2', off && 'opacity-60')}>
                          <input
                            type="checkbox"
                            checked={!off}
                            onChange={() => toggle(excluded, setExcluded, path)}
                            aria-label={`Include ${notebookName(path)}`}
                          />
                          <div className="min-w-0 flex-1">
                            <p className="truncate font-medium">{book?.title || notebookName(path)}</p>
                            <p className="truncate text-xs text-muted">
                              {notebookName(path)}
                              {bookFigures.length > 0 && ` · ${bookFigures.length} figure${bookFigures.length === 1 ? '' : 's'}`}
                              {bookData.length > 0 && ` · data: ${[...new Set(bookData)].join(', ')}`}
                            </p>
                          </div>
                          <Button
                            size="sm"
                            variant="ghost"
                            icon={<ArrowUp className="size-4" />}
                            aria-label={`Move ${notebookName(path)} up`}
                            disabled={i === 0}
                            onClick={() => setOrder(move(order, i, -1))}
                          />
                          <Button
                            size="sm"
                            variant="ghost"
                            icon={<ArrowDown className="size-4" />}
                            aria-label={`Move ${notebookName(path)} down`}
                            disabled={i === order.length - 1}
                            onClick={() => setOrder(move(order, i, 1))}
                          />
                        </li>
                      )
                    })}
                  </ol>
                  {tooMany && <Notice tone="warn">A series has at most {MAX_NOTEBOOKS} notebook parts. Leave some out.</Notice>}
                </section>
              )}

              {scan.figures.length > 0 && (
                <section className="space-y-3" aria-label="Figures">
                  <h3 className="font-semibold">Figures ({scan.figures.length})</h3>
                  <p className="text-sm text-muted">The posts place these as they are, next to the text they belong to. Click one to leave it out.</p>
                  {figuresByNotebook(scan).map(([notebook, figures]) => (
                    <div key={notebook || 'repo'} className="space-y-1">
                      <p className="text-xs font-semibold text-muted">{notebook ? notebookName(notebook) : 'Elsewhere in the repository'}</p>
                      <div className="grid grid-cols-3 gap-2 sm:grid-cols-4 xl:grid-cols-6">
                        {figures.map((figure) => {
                          const off = figuresOff.includes(figure.id)
                          return (
                            <button
                              key={figure.id}
                              type="button"
                              aria-pressed={!off}
                              title={figure.context || figure.alt || figure.id}
                              onClick={() => toggle(figuresOff, setFiguresOff, figure.id)}
                              className={cx('overflow-hidden rounded-lg border bg-white', off ? 'border-line opacity-40' : 'border-accent')}
                            >
                              <img
                                src={figure.url}
                                alt={figure.alt || figure.context || 'Figure from the repository'}
                                className="aspect-[4/3] w-full object-contain"
                                loading="lazy"
                              />
                            </button>
                          )
                        })}
                      </div>
                    </div>
                  ))}
                </section>
              )}

              {scan.datasets.length > 0 && (
                <section className="space-y-2" aria-label="Data">
                  <h3 className="font-semibold">Data</h3>
                  <div className="flex flex-wrap gap-2">
                    {scan.datasets.map((dataset) => (
                      <Badge key={dataset.id} tone={dataset.kind === 'synthetic' ? 'accent' : 'neutral'}>
                        {datasetLabel(dataset)}
                      </Badge>
                    ))}
                  </div>
                  <p className="text-xs text-muted">The posts say where the data comes from, as the code shows it.</p>
                </section>
              )}
            </Card>
          )}

          {scan && (
            <Card className="space-y-5">
              <fieldset className="space-y-2">
                <legend className="font-semibold">What to make</legend>
                <p className="text-sm text-muted">
                  Suggested: {styles.find((s) => s.id === scan.suggested)?.label ?? scan.suggested}. {scan.reason}
                </p>
                <div className="grid gap-2 xl:grid-cols-2" role="radiogroup" aria-label="What to make">
                  {styles.map((s) => (
                    <button
                      key={s.id}
                      type="button"
                      role="radio"
                      aria-checked={style === s.id}
                      onClick={() => {
                        setStyle(s.id)
                        setCompare(null)
                      }}
                      className={cx(
                        'rounded-xl border px-4 py-3 text-left',
                        style === s.id ? 'border-accent bg-accent-soft' : 'border-line hover:bg-surface-2',
                      )}
                    >
                      <span className="flex items-center gap-2 font-semibold">
                        {s.label}
                        <Badge tone={s.makes === 'series' ? 'flame' : 'neutral'}>{s.makes === 'series' ? 'Series' : 'Post'}</Badge>
                      </span>
                      <span className="block text-sm text-muted">{s.hint}</span>
                    </button>
                  ))}
                </div>
              </fieldset>
              {course && (
                <div className="flex items-center justify-between gap-4 rounded-xl border border-line px-4 py-3">
                  <div>
                    <p className="font-semibold">Part 0: introduce the course</p>
                    <p className="text-sm text-muted">
                      An opening post on what the course covers, who it is for and the data it uses, before the first notebook.
                    </p>
                  </div>
                  <Switch checked={part0} label="Part 0" onChange={setPart0} />
                </div>
              )}
              {style === 'package_course' && (
                <Slider label="Number of parts" value={partCount} min={MIN_PARTS} max={MAX_PARTS} onChange={setPartCount} format={(n) => `${n} parts`} />
              )}
              <div className="flex items-center justify-between gap-4 rounded-xl border border-line px-4 py-3">
                <div>
                  <p className="font-semibold">Compare with similar projects</p>
                  <p className="text-sm text-muted">
                    A web search for alternatives; only projects with a real link are kept.{course && ' Used in Part 0 only.'}
                  </p>
                </div>
                <Switch checked={comparing} label="Compare with similar projects" onChange={setCompare} />
              </div>
              <Field
                label="Anything to steer it? (optional)"
                htmlFor="repo-brief"
                hint="Each style has a sensible default brief; add your angle, audience or what to stress."
              >
                <Textarea
                  id="repo-brief"
                  rows={3}
                  value={brief}
                  onChange={(e) => setBrief(e.target.value)}
                  placeholder="e.g. for analysts who have never built an uplift model"
                />
              </Field>
              {start.error && <Notice tone="error">{errorText(start.error)}</Notice>}
              <Button variant="flame" size="lg" icon={<FolderGit2 className="size-5" />} disabled={!canStart} loading={start.isPending} onClick={submit}>
                {chosen.makes === 'series' ? `Plan the series (${parts} parts)` : 'Write the post'}
              </Button>
              {chosen.makes === 'series' && <p className="text-xs text-muted">Planning makes an outline you can edit; nothing is written until you choose.</p>}
            </Card>
          )}
        </div>
        <Card className="h-fit space-y-5">
          <PostSettingsFields dials={dials} setDials={setDials} persona={persona} brief={brief} what={chosen.makes === 'series' ? 'each part' : 'post'} />
        </Card>
      </div>
    </>
  )
}
