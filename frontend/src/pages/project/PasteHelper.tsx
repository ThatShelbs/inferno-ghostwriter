import { Check, ClipboardCopy, ImageIcon, RotateCcw, Type } from 'lucide-react'
import { useMemo, useState } from 'react'

import { errorText } from '../../api/client'
import { usePasteImages } from '../../api/hooks'
import { Button, Notice, Spinner } from '../../components/ui'
import { nextIndex, pasteSteps, stepHint, stepKey, stepLabel, type PasteStep } from '../../lib/pasteSteps'

type ClipboardWindow = Window & typeof globalThis

/** Put one step on the clipboard from `win` (the floating window when the helper floats: it has the focus). */
async function copyStep(win: ClipboardWindow, step: PasteStep) {
  if (step.kind === 'caption') {
    await win.navigator.clipboard.writeText(step.image.caption)
    return
  }
  const url = new URL(step.image.png_url, window.location.origin).href
  // A promise keeps the click's permission to write while the picture downloads (Chrome, Edge, Safari).
  const png = fetch(url).then((r) => {
    if (!r.ok) throw new Error(`The picture could not be loaded (${r.status}).`)
    return r.blob()
  })
  await win.navigator.clipboard.write([new win.ClipboardItem({ 'image/png': png })])
}

/**
 * Copies the post's pictures and captions one at a time, in reading order, for an editor that will not take them in a
 * pasted article (Medium). `win` is the window it is rendered in.
 */
export function PasteHelper({ projectId, platform, win = window }: { projectId: number; platform: string; win?: Window }) {
  const images = usePasteImages(projectId, platform, true)
  const steps = useMemo(() => pasteSteps(images.data ?? []), [images.data])
  const [index, setIndex] = useState(0)
  const [done, setDone] = useState<Set<string>>(new Set())
  const [last, setLast] = useState<PasteStep | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState<string | null>(null)

  const copy = async (step: PasteStep) => {
    setError(null)
    setBusy(stepKey(step))
    try {
      await copyStep(win as ClipboardWindow, step)
      setDone((d) => new Set(d).add(stepKey(step)))
      setLast(step)
      const at = steps.findIndex((s) => stepKey(s) === stepKey(step))
      setIndex(nextIndex(steps, at))
    } catch (e) {
      setError(errorText(e))
    } finally {
      setBusy(null)
    }
  }

  if (images.isLoading) return <Spinner label="Loading the images" />
  if (images.error) return <Notice tone="error">{errorText(images.error)}</Notice>
  if (!steps.length) return <p className="text-sm text-muted">This post has no pictures to paste.</p>

  const current = index >= 0 ? steps[index] : null
  return (
    <div className="space-y-3 text-sm">
      <div className="flex items-center justify-between gap-2">
        <p className="font-semibold">
          {done.size} of {steps.length} copied
        </p>
        <Button
          size="sm"
          variant="ghost"
          icon={<RotateCcw className="size-4" />}
          onClick={() => {
            setIndex(0)
            setDone(new Set())
            setLast(null)
          }}
        >
          Start over
        </Button>
      </div>
      {current ? (
        <Button
          className="w-full"
          variant="flame"
          icon={<ClipboardCopy className="size-4" />}
          loading={busy === stepKey(current)}
          onClick={() => void copy(current)}
        >
          {stepLabel(current)}
        </Button>
      ) : (
        <Notice tone="success">Every image and caption is copied. Done!</Notice>
      )}
      {last && (
        <p role="status" className="rounded-lg bg-accent-soft px-3 py-2">
          <strong>Copied {last.kind === 'image' ? `image ${last.image.number}` : `caption ${last.image.number}`}.</strong> {stepHint(last, platform)}
        </p>
      )}
      {error && <Notice tone="error">Could not copy: {error}</Notice>}
      <ol className="space-y-2">
        {(images.data ?? []).map((image) => {
          const imageDone = done.has(`image:${image.slot_id}`)
          const captionDone = done.has(`caption:${image.slot_id}`)
          return (
            <li key={image.slot_id} className="flex items-center gap-3 rounded-lg border border-line p-2">
              <img src={new URL(image.png_url, window.location.origin).href} alt="" className="h-10 w-16 shrink-0 rounded object-contain" />
              <div className="min-w-0 flex-1">
                <p className="truncate font-semibold">
                  {image.number}. {image.label}
                </p>
                <p className="truncate text-xs text-muted" title={image.caption}>
                  {image.caption || 'No caption'}
                </p>
              </div>
              <div className="flex shrink-0 gap-1">
                <Button
                  size="sm"
                  variant="secondary"
                  aria-label={`Copy image ${image.number}`}
                  icon={imageDone ? <Check className="size-4" /> : <ImageIcon className="size-4" />}
                  loading={busy === `image:${image.slot_id}`}
                  onClick={() => void copy({ kind: 'image', image })}
                />
                {image.caption.trim() && (
                  <Button
                    size="sm"
                    variant="secondary"
                    aria-label={`Copy caption ${image.number}`}
                    icon={captionDone ? <Check className="size-4" /> : <Type className="size-4" />}
                    onClick={() => void copy({ kind: 'caption', image })}
                  />
                )}
              </div>
            </li>
          )
        })}
      </ol>
    </div>
  )
}
