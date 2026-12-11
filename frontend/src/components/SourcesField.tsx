import { FileText, FolderOpen, GitBranch, Globe, Image as ImageIcon, Paperclip, X } from 'lucide-react'
import { useRef, useState, type Dispatch, type SetStateAction } from 'react'
import { Link } from 'react-router'

import { errorText } from '../api/client'
import { useSourceMutations } from '../api/hooks'
import {
  KIND_LABELS,
  MAX_SOURCES,
  ROLES,
  cleanInput,
  detectSourceKind,
  hasProblem,
  newDraft,
  previewText,
  toSourceIn,
  type SourceDraft,
  type SourceKind,
  type SourceRole,
} from '../lib/sources'
import { Button, Input, Select, Spinner, Textarea } from './ui'

const ICONS: Record<SourceKind, typeof Globe> = { github: GitBranch, folder: FolderOpen, web: Globe, text: FileText, image: ImageIcon }

/**
 * What the post is about: a GitHub repo, a folder or file on this computer, a web page or post, pasted text, or a
 * screenshot. Each one is checked as soon as it is added (no model call), so the author sees what will be read.
 */
export function SourcesField({
  sources,
  setSources,
  idPrefix = '',
}: {
  sources: SourceDraft[]
  setSources: Dispatch<SetStateAction<SourceDraft[]>>
  idPrefix?: string
}) {
  const { preview, uploadScreenshot } = useSourceMutations()
  const [line, setLine] = useState('')
  const [pasting, setPasting] = useState(false)
  const [text, setText] = useState('')
  const [notice, setNotice] = useState<string | null>(null)
  const files = useRef<HTMLInputElement>(null)
  const full = sources.length >= MAX_SOURCES

  const patch = (key: string, change: Partial<SourceDraft>) => setSources((list) => list.map((s) => (s.key === key ? { ...s, ...change } : s)))

  const check = (draft: SourceDraft) => {
    preview.mutate(toSourceIn(draft), {
      onSuccess: (found) => patch(draft.key, { check: 'ok', preview: found, label: found.label || draft.label, problem: undefined }),
      onError: (error) => patch(draft.key, { check: 'error', problem: errorText(error) }),
    })
  }

  const add = (draft: SourceDraft) => {
    setNotice(null)
    const checked = { ...draft, check: 'checking' as const }
    setSources((list) => [...list, checked])
    check(checked)
  }

  const addLine = () => {
    const ref = cleanInput(line)
    const kind = detectSourceKind(ref)
    if (!ref) return
    if (!kind) {
      setNotice('Paste a GitHub or web address, or the path to a folder or file on this computer. To use text instead, choose “Paste text”.')
      return
    }
    add(newDraft(kind, { ref }))
    setLine('')
  }

  const addText = () => {
    if (text.trim().length < 3) return
    setSources((list) => [...list, newDraft('text', { text: text.trim() })])
    setText('')
    setPasting(false)
  }

  const attach = (file: File) => {
    setNotice(null)
    const draft = { ...newDraft('image'), label: file.name || 'Screenshot', check: 'checking' as const }
    setSources((list) => [...list, draft])
    uploadScreenshot.mutate(file, {
      onSuccess: (saved) => patch(draft.key, { file_id: saved.file_id, check: 'ok' }),
      onError: (error) => patch(draft.key, { check: 'error', problem: errorText(error) }),
    })
  }

  const pickedImage = (items: DataTransferItemList | undefined) => Array.from(items ?? []).find((i) => i.kind === 'file' && i.type.startsWith('image/'))

  return (
    <div className="space-y-3">
      {sources.length > 0 && (
        <ul className="space-y-2">
          {sources.map((s) => {
            const Icon = ICONS[s.kind]
            return (
              <li key={s.key} className="space-y-2 rounded-lg border border-line bg-surface-2 p-3">
                <div className="flex items-start gap-2">
                  <Icon className="mt-0.5 size-4 shrink-0 text-accent" aria-hidden />
                  <div className="min-w-0 flex-1">
                    <p className="truncate text-sm font-semibold" title={s.ref || s.label}>
                      {s.label}
                      <span className="ml-2 font-normal text-muted">{KIND_LABELS[s.kind]}</span>
                    </p>
                    {s.check === 'checking' && <Spinner label="Looking…" />}
                    {s.check === 'ok' && s.preview && <p className="text-xs text-muted">{previewText(s.preview)}</p>}
                    {s.check === 'ok' && (s.kind === 'github' || s.kind === 'folder') && (
                      <p className="text-xs text-muted">
                        Writing about this repo?{' '}
                        <Link className="font-semibold text-accent underline" to={`/repos/new?ref=${encodeURIComponent(s.ref ?? '')}`}>
                          Make a repo post or series instead
                        </Link>{' '}
                        (uses its figures, data and facts).
                      </p>
                    )}
                    {s.check === 'error' && (
                      <p className="text-xs text-danger" role="alert">
                        {s.problem}{' '}
                        {s.kind !== 'text' && s.kind !== 'image' && (
                          <button type="button" className="font-semibold underline" onClick={() => check({ ...s, check: 'checking' })}>
                            Check again
                          </button>
                        )}
                      </p>
                    )}
                  </div>
                  <button
                    type="button"
                    aria-label={`Remove ${s.label}`}
                    className="rounded p-1 text-muted hover:bg-surface-2 hover:text-danger"
                    onClick={() => setSources((list) => list.filter((x) => x.key !== s.key))}
                  >
                    <X className="size-4" aria-hidden />
                  </button>
                </div>
                <div className="grid gap-2 sm:grid-cols-[12rem_minmax(0,1fr)]">
                  <Select
                    aria-label={`How ${s.label} relates to the post`}
                    value={s.role ?? 'auto'}
                    onChange={(e) => patch(s.key, { role: e.target.value as SourceRole })}
                  >
                    {ROLES.map(([value, label]) => (
                      <option key={value} value={value}>
                        {label}
                      </option>
                    ))}
                  </Select>
                  <Input
                    aria-label={`Note about ${s.label}`}
                    value={s.note ?? ''}
                    maxLength={500}
                    placeholder="Optional: what to focus on, or how to use it"
                    onChange={(e) => patch(s.key, { note: e.target.value })}
                  />
                </div>
              </li>
            )
          })}
        </ul>
      )}

      {!full && (
        <div className="space-y-2">
          <div className="flex gap-2">
            <Input
              id={`${idPrefix}source-line`}
              aria-label="Add a source"
              value={line}
              placeholder="Paste a GitHub repo, web page, tweet link, or folder path"
              onChange={(e) => setLine(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === 'Enter') {
                  // Enter adds the source; it must not submit the surrounding form.
                  e.preventDefault()
                  e.stopPropagation()
                  addLine()
                }
              }}
              onPaste={(e) => {
                const image = pickedImage(e.clipboardData?.items)
                const file = image?.getAsFile()
                if (file) {
                  e.preventDefault()
                  attach(file)
                }
              }}
            />
            <Button type="button" variant="secondary" onClick={addLine} disabled={!line.trim()}>
              Add
            </Button>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <Button
              type="button"
              size="sm"
              variant="ghost"
              icon={<FileText className="size-4" />}
              onClick={() => setPasting((v) => !v)}
              aria-expanded={pasting}
            >
              Paste text
            </Button>
            <Button type="button" size="sm" variant="ghost" icon={<Paperclip className="size-4" />} onClick={() => files.current?.click()}>
              Attach a screenshot
            </Button>
            <input
              ref={files}
              type="file"
              accept="image/png,image/jpeg,image/webp,image/gif"
              className="hidden"
              aria-label="Screenshot file"
              onChange={(e) => {
                const file = e.target.files?.[0]
                if (file) attach(file)
                e.target.value = ''
              }}
            />
            <span className="text-xs text-muted">You can also paste an image here with Ctrl/Cmd + V.</span>
          </div>
          {pasting && (
            <div className="space-y-2">
              <Textarea
                id={`${idPrefix}source-text`}
                aria-label="Text to use as a source"
                rows={5}
                value={text}
                onChange={(e) => setText(e.target.value)}
                placeholder="A tweet, an article excerpt, notes, an email: anything the post should build on"
              />
              <Button type="button" size="sm" variant="secondary" onClick={addText} disabled={text.trim().length < 3}>
                Add this text
              </Button>
            </div>
          )}
        </div>
      )}
      {full && <p className="text-xs text-muted">A post can use up to {MAX_SOURCES} sources.</p>}
      {notice && <p className="text-sm text-danger">{notice}</p>}
      {hasProblem(sources) && <p className="text-xs text-muted">Fix or remove the sources that have problems before writing.</p>}
    </div>
  )
}
