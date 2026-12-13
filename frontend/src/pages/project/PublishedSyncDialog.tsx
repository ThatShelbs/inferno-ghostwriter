import { ArrowRight, RefreshCw } from 'lucide-react'
import { useState } from 'react'

import { errorText } from '../../api/client'
import { usePublishedSync } from '../../api/hooks'
import type { ProjectOut, SyncPreviewOut } from '../../api/types.gen'
import { useJob } from '../../api/useJob'
import { Badge, Button, Dialog, Field, Input, Notice, ProgressBar, Switch } from '../../components/ui'
import { ACTION_LABELS, pasteSummary, previewSummary, textToHtml } from '../../lib/published'

/**
 * Sync from published: the author polished the post on the platform (wording, a swapped picture) and brings that
 * version back, from the story's address or a paste. Preview first; applying is one undo point in the text history.
 */
export function PublishedSyncDialog({ project, open, onClose }: { project: ProjectOut; open: boolean; onClose: () => void }) {
  const sync = usePublishedSync(project.id)
  const [url, setUrl] = useState(project.published_url ?? '')
  const [pasted, setPasted] = useState('')
  const [preview, setPreview] = useState<SyncPreviewOut | null>(null)
  const [learn, setLearn] = useState(true)
  const [markPublished, setMarkPublished] = useState(project.stage !== 'published')
  const [jobId, setJobId] = useState<string | null>(null)
  const [done, setDone] = useState(false)
  const job = useJob(jobId, (state) => {
    void sync.refresh()
    if (state.status === 'succeeded') setDone(true)
  })
  const summary = pasted ? pasteSummary(pasted) : null

  const reset = () => {
    setPreview(null)
    setPasted('')
    setJobId(null)
    setDone(false)
    sync.preview.reset()
    sync.apply.reset()
  }
  const close = () => {
    reset()
    onClose()
  }

  const read = () => sync.preview.mutate(pasted ? { html: pasted, url: url.trim() } : { url: url.trim() }, { onSuccess: (data) => setPreview(data) })
  const apply = () => preview && sync.apply.mutate({ token: preview.token, learn, mark_published: markPublished }, { onSuccess: (data) => setJobId(data.id) })

  return (
    <Dialog open={open} onClose={close} title="Sync from published" wide>
      {done ? (
        <div className="space-y-3">
          <Notice tone="success" title="Synced">
            The post now matches the published version. To undo, restore the newest version in the text history.
          </Notice>
          <div className="flex justify-end">
            <Button onClick={close}>Done</Button>
          </div>
        </div>
      ) : jobId ? (
        <div className="space-y-2">
          <ProgressBar value={job.progress} label="Sync progress" />
          <p className="text-xs text-muted">{job.message || 'Working…'}</p>
          {job.status === 'failed' && <Notice tone="error">{job.error}</Notice>}
        </div>
      ) : preview ? (
        <PreviewView
          preview={preview}
          learn={learn}
          setLearn={setLearn}
          markPublished={markPublished}
          setMarkPublished={setMarkPublished}
          onBack={() => setPreview(null)}
          onApply={apply}
          applying={sync.apply.isPending}
          error={sync.apply.error ? errorText(sync.apply.error) : null}
        />
      ) : (
        <div className="space-y-4">
          <p className="text-sm text-muted">
            Edited the post on Medium after pasting it? Bring that version back here: the wording, captions and any picture you swapped. You see every change
            before anything is saved.
          </p>
          <Field
            label="Story address"
            htmlFor="published-url"
            hint="A public story is read from your Medium RSS feed (your latest stories). For a draft or a member-only story, paste it below."
          >
            <Input id="published-url" type="url" placeholder="https://medium.com/@you/your-story-…" value={url} onChange={(e) => setUrl(e.target.value)} />
          </Field>
          <div>
            <p className="mb-1 text-sm font-semibold">Or paste the story</p>
            <div
              role="textbox"
              tabIndex={0}
              aria-label="Paste the published story here"
              contentEditable
              suppressContentEditableWarning
              onPaste={(e) => {
                e.preventDefault()
                const html = e.clipboardData.getData('text/html')
                const text = e.clipboardData.getData('text/plain')
                setPasted(html || textToHtml(text))
              }}
              onKeyDown={(e) => {
                if (!(e.ctrlKey || e.metaKey) && e.key.length === 1) e.preventDefault()
              }}
              className="min-h-20 rounded-lg border border-dashed border-line bg-surface-2 p-3 text-sm text-muted focus:outline-2 focus:outline-accent"
            >
              {summary
                ? `Pasted ${summary.words.toLocaleString()} word${summary.words === 1 ? '' : 's'} and ${summary.images} image${summary.images === 1 ? '' : 's'}.`
                : 'On Medium, open the story (or its editor), press Ctrl+A, then Ctrl+C, and paste here with Ctrl+V.'}
            </div>
            {pasted && (
              <Button size="sm" variant="ghost" className="mt-1" onClick={() => setPasted('')}>
                Clear the paste
              </Button>
            )}
          </div>
          {sync.preview.error && <Notice tone="error">{errorText(sync.preview.error)}</Notice>}
          <div className="flex justify-end gap-2">
            <Button variant="secondary" onClick={close}>
              Cancel
            </Button>
            <Button icon={<RefreshCw className="size-4" />} loading={sync.preview.isPending} disabled={!pasted && !url.trim()} onClick={read}>
              Preview changes
            </Button>
          </div>
        </div>
      )}
    </Dialog>
  )
}

function PreviewView({
  preview,
  learn,
  setLearn,
  markPublished,
  setMarkPublished,
  onBack,
  onApply,
  applying,
  error,
}: {
  preview: SyncPreviewOut
  learn: boolean
  setLearn: (v: boolean) => void
  markPublished: boolean
  setMarkPublished: (v: boolean) => void
  onBack: () => void
  onApply: () => void
  applying: boolean
  error: string | null
}) {
  const pictures = preview.images.filter((i) => i.action !== 'kept' || i.caption != null)
  return (
    <div className="space-y-4 text-sm">
      <Notice tone={preview.unchanged ? 'success' : 'info'}>{previewSummary(preview)}</Notice>
      {preview.warnings.map((w) => (
        <Notice key={w} tone="warn">
          {w}
        </Notice>
      ))}
      {(preview.title_changed || preview.subtitle_changed) && (
        <div className="space-y-1 rounded-xl border border-line p-3">
          {preview.title_changed && <Change label="Title" before={preview.old_title} after={preview.title} />}
          {preview.subtitle_changed && <Change label="Subtitle" before={preview.old_subtitle} after={preview.subtitle} />}
        </div>
      )}
      {preview.changes.length > 0 && (
        <details className="rounded-xl border border-line p-3" open={preview.changes.length <= 3}>
          <summary className="cursor-pointer font-semibold">
            {preview.changes.length} changed paragraph{preview.changes.length === 1 ? '' : 's'}
          </summary>
          <ol className="mt-2 max-h-72 space-y-2 overflow-y-auto">
            {preview.changes.map((c, i) => (
              <li key={i} className="space-y-1 rounded-lg bg-surface-2 p-2">
                {c.before && <p className="whitespace-pre-wrap text-muted line-through decoration-danger/60">{c.before}</p>}
                {c.after ? <p className="whitespace-pre-wrap">{c.after}</p> : <p className="text-xs text-muted">(removed)</p>}
              </li>
            ))}
          </ol>
        </details>
      )}
      {pictures.length > 0 && (
        <ul className="space-y-2">
          {pictures.map((image) => (
            <li key={`${image.action}-${image.slot_id}`} className="flex items-center gap-3 rounded-xl border border-line p-2">
              {image.current_url ? <img src={image.current_url} alt="" className="h-12 w-20 rounded object-contain" /> : <span className="w-20" />}
              {image.published_url && (
                <>
                  <ArrowRight className="size-4 shrink-0 text-muted" aria-hidden />
                  <img src={image.published_url} alt="" className="h-12 w-20 rounded object-contain" />
                </>
              )}
              <div className="min-w-0 flex-1">
                <p className="font-semibold">
                  {image.label}{' '}
                  <Badge tone={image.action === 'remove' ? 'danger' : image.action === 'kept' ? 'neutral' : 'accent'}>{ACTION_LABELS[image.action]}</Badge>
                </p>
                {image.caption != null && <p className="truncate text-xs">Caption: {image.caption || '(none)'}</p>}
                {image.note && <p className="text-xs text-muted">{image.note}</p>}
              </div>
            </li>
          ))}
        </ul>
      )}
      <div className="space-y-2">
        <label className="flex items-center gap-3">
          <Switch checked={learn} onChange={setLearn} label="Learn from my edits" />
          <span>Learn from my edits (short wording fixes teach this persona)</span>
        </label>
        {preview.stage !== 'published' && (
          <label className="flex items-center gap-3">
            <Switch checked={markPublished} onChange={setMarkPublished} label="Mark the post as published" />
            <span>Mark the post as published (compares it with what was generated, so the persona learns)</span>
          </label>
        )}
      </div>
      {error && <Notice tone="error">{error}</Notice>}
      <div className="flex justify-end gap-2">
        <Button variant="secondary" onClick={onBack}>
          Back
        </Button>
        <Button onClick={onApply} loading={applying} disabled={preview.unchanged && !markPublished}>
          {preview.unchanged ? 'Mark as published' : 'Sync the post'}
        </Button>
      </div>
    </div>
  )
}

function Change({ label, before, after }: { label: string; before: string; after: string }) {
  return (
    <p>
      <span className="font-semibold">{label}:</span> <span className="text-muted line-through decoration-danger/60">{before || '(none)'}</span>{' '}
      <ArrowRight className="inline size-3 text-muted" aria-hidden /> {after}
    </p>
  )
}
