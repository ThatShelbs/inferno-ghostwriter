import { Check, ClipboardCopy, Download, FileCode, FileText, FileType, Images, RefreshCw, Sparkles } from 'lucide-react'
import { useEffect, useState } from 'react'
import { createPortal } from 'react-dom'

import { errorText } from '../../api/client'
import { fetchCopyHtml, useKit, useLinkedInPost, useWriteLinkedInPost } from '../../api/hooks'
import { Button, Dialog, Notice, Textarea } from '../../components/ui'
import { cx } from '../../lib/cx'
import { canFloat, openFloating } from '../../lib/floatingWindow'
import { KitPanel } from './KitPanel'
import { PasteHelper } from './PasteHelper'

const POST_LIMIT = 3000
const SEE_MORE_AT = 210

const PLATFORMS = [
  {
    id: 'medium',
    name: 'Medium',
    tip: 'Copy the article and paste it into a new Medium story: the title and subtitle land in Medium’s own fields, and each picture is a line such as “[Image 2 of 6: paste it here]”. Then paste the images: the helper copies each picture and its caption in turn (Medium drops pictures pasted inside an article).',
  },
  {
    id: 'substack',
    name: 'Substack',
    tip: 'Paste the title and subtitle into Substack’s fields (they are in the zip README), then paste the body. Use thumbnail.png as the social preview.',
  },
  {
    id: 'linkedin',
    name: 'LinkedIn',
    tip: 'Paste into “Write article” with the 1920×1080 cover. The zip adds a feed post and a swipeable document carousel (PDF + editable PowerPoint).',
  },
  {
    id: 'x',
    name: 'X',
    tip: 'Start an X Article, upload the 1500×600 header, paste the title, then paste the body. The zip adds a teaser post under 280 characters.',
  },
  { id: 'gumroad', name: 'Gumroad', tip: 'The zip includes a print-ready PDF plus an HTML version and a cover image.' },
  { id: 'markdown', name: 'Markdown', tip: 'Front matter for dev.to, Hashnode, Ghost or a static site, plus a Word version.' },
  { id: 'kit', name: 'GitHub kit', tip: '' },
] as const

/** The whole article as one file, whatever the platform (`GET /api/projects/{id}/download/{fmt}`). */
const FILES = [
  { id: 'pdf', name: 'PDF', hint: 'Ready to print or send', Icon: FileText },
  { id: 'docx', name: 'Word', hint: 'Opens in Google Docs too', Icon: FileType },
  { id: 'html', name: 'HTML', hint: 'One web page, images inside', Icon: FileCode },
] as const

const COPYABLE = new Set(['medium', 'substack', 'linkedin', 'x'])

function useCopied() {
  const [copied, setCopied] = useState<string | null>(null)
  const flash = (what: string) => {
    setCopied(what)
    setTimeout(() => setCopied(null), 2500)
  }
  return [copied, flash] as const
}

function LinkedInPost({ projectId }: { projectId: number }) {
  const post = useLinkedInPost(projectId, true)
  const write = useWriteLinkedInPost(projectId)
  const [draft, setDraft] = useState<string | null>(null)
  const [copied, flash] = useCopied()
  const text = draft ?? post.data?.text ?? ''

  return (
    <div className="space-y-2 rounded-xl border border-line p-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="font-semibold">Feed post</p>
        <span className={cx('text-xs tabular-nums', text.length > POST_LIMIT ? 'text-danger' : 'text-muted')}>
          {text.length.toLocaleString()} / {POST_LIMIT.toLocaleString()}
        </span>
      </div>
      <p className="text-xs text-muted">
        {post.data?.written_by === 'claude' ? 'Written by Claude in your voice.' : 'A starter built from your article. Let Claude write one in your voice.'} The
        first ~{SEE_MORE_AT} characters show before “…see more”.
      </p>
      <Textarea aria-label="LinkedIn feed post" rows={9} className="text-sm" value={text} onChange={(e) => setDraft(e.target.value)} />
      <div className="flex flex-wrap gap-2">
        <Button
          size="sm"
          icon={<Sparkles className="size-4" />}
          loading={write.isPending}
          onClick={() => write.mutate(undefined, { onSuccess: () => setDraft(null) })}
        >
          {post.data?.written_by === 'claude' ? 'Rewrite with Claude' : 'Write with Claude'}
        </Button>
        <Button
          size="sm"
          variant="secondary"
          icon={copied ? <Check className="size-4" /> : <ClipboardCopy className="size-4" />}
          disabled={!text}
          onClick={async () => {
            await navigator.clipboard.writeText(text)
            flash('post')
          }}
        >
          {copied ? 'Copied!' : 'Copy post'}
        </Button>
      </div>
      {(write.error || post.error) && <Notice tone="error">{errorText(write.error ?? post.error)}</Notice>}
    </div>
  )
}

export function ExportDialog({
  projectId,
  open,
  onClose,
  initial = 'medium',
  missingAlt = [],
  onSync,
}: {
  projectId: number
  open: boolean
  onClose: () => void
  initial?: string
  /** Images in the post with no alt text (exports never fail on it; the author is warned). */
  missingAlt?: string[]
  /** Open "Sync from published" (bring back the version edited on the platform). */
  onSync?: () => void
}) {
  const [platform, setPlatform] = useState<string>(initial)
  const [copied, flash] = useCopied()
  const [error, setError] = useState<string | null>(null)
  const [copying, setCopying] = useState(false)
  const current = PLATFORMS.find((p) => p.id === platform) ?? PLATFORMS[0]
  const kit = useKit(projectId, open)
  // The paste helper: an always-on-top window where the browser has one, else inline in this dialog.
  const [floating, setFloating] = useState<{ win: Window; platform: string } | null>(null)
  const [inline, setInline] = useState(false)
  useEffect(() => () => floating?.win.close(), [floating])

  const openHelper = async () => {
    floating?.win.close()
    const win = canFloat() ? await openFloating(`Paste images · ${current.name}`) : null
    if (!win) {
      setInline(true)
      return
    }
    win.addEventListener('pagehide', () => setFloating((f) => (f?.win === win ? null : f)))
    setFloating({ win, platform })
  }

  const copy = async () => {
    setError(null)
    setCopying(true)
    try {
      const { html } = await fetchCopyHtml(projectId, platform)
      const plain = new DOMParser().parseFromString(html, 'text/html').body.innerText
      await navigator.clipboard.write([
        new ClipboardItem({ 'text/html': new Blob([html], { type: 'text/html' }), 'text/plain': new Blob([plain], { type: 'text/plain' }) }),
      ])
      flash('article')
    } catch (e) {
      setError(errorText(e))
    } finally {
      setCopying(false)
    }
  }

  return (
    <>
      <Dialog open={open} onClose={onClose} title="Export your post" wide={platform === 'linkedin' || platform === 'kit'}>
        <div className="space-y-5">
          <section aria-labelledby="export-files" className="space-y-2">
            <h3 id="export-files" className="text-sm font-semibold">
              Download the article
            </h3>
            <div className="grid grid-cols-1 gap-2 sm:grid-cols-3">
              {FILES.map(({ id, name, hint, Icon }) => (
                <a
                  key={id}
                  href={`/api/projects/${projectId}/download/${id}`}
                  download
                  className="flex items-start gap-2 rounded-xl border border-line px-4 py-3 hover:bg-surface-2"
                >
                  <Icon className="mt-0.5 size-4 shrink-0 text-accent" aria-hidden />
                  <span>
                    <span className="block font-semibold">{name}</span>
                    <span className="block text-xs text-muted">{hint}</span>
                  </span>
                </a>
              ))}
            </div>
          </section>
          <h3 className="text-sm font-semibold">Publish on a platform</h3>
          <div className="grid grid-cols-2 gap-2 sm:grid-cols-3" role="radiogroup" aria-label="Platform">
            {PLATFORMS.map((p) => (
              <button
                key={p.id}
                type="button"
                role="radio"
                aria-checked={platform === p.id}
                onClick={() => {
                  setPlatform(p.id)
                  setInline(false)
                }}
                className={cx(
                  'rounded-xl border px-4 py-3 text-left font-semibold',
                  platform === p.id ? 'border-accent bg-accent-soft' : 'border-line hover:bg-surface-2',
                )}
              >
                {p.name}
                {p.id === 'kit' && kit.data?.fit.recommended && <span className="ml-2 text-xs font-normal text-accent">Recommended</span>}
              </button>
            ))}
          </div>
          {platform === 'kit' ? (
            open && <KitPanel projectId={projectId} />
          ) : (
            <>
              <p className="text-sm text-muted">{current.tip}</p>
              <div className="flex flex-wrap gap-2">
                {COPYABLE.has(platform) && (
                  <Button icon={copied ? <Check className="size-4" /> : <ClipboardCopy className="size-4" />} onClick={copy} loading={copying}>
                    {copied
                      ? 'Copied!'
                      : platform === 'medium'
                        ? 'Copy article'
                        : platform === 'linkedin'
                          ? 'Copy article for LinkedIn'
                          : `Copy for ${current.name}`}
                  </Button>
                )}
                {COPYABLE.has(platform) && (
                  <Button variant={platform === 'medium' ? 'primary' : 'secondary'} icon={<Images className="size-4" />} onClick={() => void openHelper()}>
                    {platform === 'medium' ? 'Paste images' : 'Images one by one'}
                  </Button>
                )}
                <a href={`/api/projects/${projectId}/export/${platform}`} download>
                  <Button variant={COPYABLE.has(platform) ? 'secondary' : 'primary'} icon={<Download className="size-4" />}>
                    Download bundle (.zip)
                  </Button>
                </a>
              </div>
              {error && <Notice tone="error">Could not copy: {error}. Download the bundle instead.</Notice>}
              {inline && COPYABLE.has(platform) && (
                <div className="rounded-xl border border-line p-3">
                  <PasteHelper projectId={projectId} platform={platform} />
                </div>
              )}
              {platform === 'medium' && onSync && (
                <p className="flex flex-wrap items-center gap-2 text-sm text-muted">
                  Edited it on Medium after pasting?
                  <Button size="sm" variant="ghost" icon={<RefreshCw className="size-4" />} onClick={onSync}>
                    Sync it back
                  </Button>
                </p>
              )}
              {missingAlt.length > 0 && (
                <Notice tone="warn" title="Some images have no alt text">
                  {missingAlt.join(', ')}: add it with Caption &amp; alt text on each image. Until then the export uses the image’s purpose.
                </Notice>
              )}
            </>
          )}
          {platform === 'linkedin' && open && <LinkedInPost projectId={projectId} />}
        </div>
      </Dialog>
      {floating &&
        createPortal(
          <div className="p-4">
            <PasteHelper projectId={projectId} platform={floating.platform} win={floating.win} />
          </div>,
          floating.win.document.body,
        )}
    </>
  )
}
