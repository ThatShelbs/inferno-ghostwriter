import { useQueryClient } from '@tanstack/react-query'
import { Palette, RefreshCw, Undo2, Wand2 } from 'lucide-react'
import { useState } from 'react'

import { errorText } from '../../api/client'
import { keys, useImageMutations, usePersonas, useProjectMutations } from '../../api/hooks'
import type { ProjectOut } from '../../api/types.gen'
import { isStopped, useJob } from '../../api/useJob'
import { textSyncNote, type TextSyncNote } from '../../lib/textSync'
import { BrandKitFields } from '../../components/BrandKitFields'
import { StopButton } from '../../components/StopButton'
import { brandKitOf, isEmptyBrandKit } from '../../lib/brandKit'
import { drawable } from '../../lib/studio'
import { Button, Card, Dialog, Notice, ProgressBar } from '../../components/ui'
import { ImageStudio } from './ImageStudio'

/** This post's image look, and a one-click redraw of every image in it. */
export function BrandKitCard({ project, disabled }: { project: ProjectOut; disabled?: boolean }) {
  const qc = useQueryClient()
  const { update, restoreRevision } = useProjectMutations(project.id)
  const { redrawAll } = useImageMutations(project.id)
  const { data: personas = [] } = usePersonas()
  const persona = personas.find((p) => p.id === project.persona_id)
  const [open, setOpen] = useState(false)
  const [studio, setStudio] = useState(false)
  const [confirm, setConfirm] = useState(false)
  // The images a plain redraw-all touches (uploads and hands-on charts are left alone).
  const drawn = drawable(project.images ?? []).length
  const [kit, setKit] = useState(() => brandKitOf(project.brand_kit))
  const [jobId, setJobId] = useState<string | null>(null)
  const [textNote, setTextNote] = useState<TextSyncNote | null>(null)
  // After a chart switch from Image studio: the oldest text version it made (restoring it undoes every switched chart).
  const [undoRevision, setUndoRevision] = useState<number | null>(null)
  const [failure, setFailure] = useState('')
  const job = useJob(jobId, (state) => {
    setJobId(null)
    setFailure(state.status === 'failed' && !isStopped(state) ? state.error || 'Something went wrong. Try again.' : '')
    const switched = state.status === 'succeeded' && state.result?.undo === 'revision'
    setTextNote(textSyncNote(state, switched ? 'Use Undo below.' : undefined))
    setUndoRevision(switched ? Math.max(0, Number(state.result?.undo_revisions ?? 1) - 1) : null)
    void qc.invalidateQueries({ queryKey: keys.project(project.id) })
  })
  const start = (id: string) => {
    setTextNote(null)
    setUndoRevision(null)
    setFailure('')
    setJobId(id)
  }
  const undoSwitch = () =>
    undoRevision !== null &&
    restoreRevision.mutate(undoRevision, {
      onSuccess: () => {
        setUndoRevision(null)
        setTextNote(null)
        void qc.invalidateQueries({ queryKey: keys.project(project.id) })
      },
    })
  const saved = brandKitOf(project.brand_kit)
  // After a brand kit change every picture keeps its idea and takes the new look (no new pitching, no critique).
  const redraw = () => redrawAll.mutate({ fresh: false, improve: false }, { onSuccess: (j) => start(j.id) })
  const save = (thenRedraw: boolean) =>
    update.mutate(
      { brand_kit: kit },
      {
        onSuccess: () => {
          setOpen(false)
          if (thenRedraw) redraw()
        },
      },
    )

  return (
    <Card className="space-y-3">
      <div className="flex items-center justify-between gap-2">
        <h2 className="font-bold">Image brand kit</h2>
        <Button
          size="sm"
          variant="ghost"
          icon={<Palette className="size-4" />}
          disabled={disabled}
          onClick={() => {
            setKit(brandKitOf(project.brand_kit))
            setOpen(true)
          }}
        >
          Edit
        </Button>
      </div>
      {isEmptyBrandKit(saved) ? (
        <p className="text-sm text-muted">Using {persona ? `${persona.name}'s` : 'the persona’s'} visual style.</p>
      ) : (
        <div className="space-y-2 text-sm">
          {saved.style && <p>{saved.style}</p>}
          {saved.palette.length > 0 && (
            <div className="flex gap-1" aria-label="Palette">
              {saved.palette.map((color) => (
                // Swatches show the author's chosen colors, so they are data, not theme tokens.
                <span key={color} className="size-5 rounded border border-line" style={{ background: color }} title={color} />
              ))}
            </div>
          )}
          {(saved.font || saved.motif) && (
            <p className="text-muted">{[saved.font && `Font: ${saved.font}`, saved.motif && `Motif: ${saved.motif}`].filter(Boolean).join(' · ')}</p>
          )}
        </div>
      )}
      {jobId ? (
        <div className="space-y-1">
          <ProgressBar value={job.progress} label={job.message || 'Working on the images'} />
          <p className="text-xs text-muted">{job.message || 'Starting'}</p>
          <StopButton jobId={jobId} title="Images already drawn stay; the rest keep the picture they have" />
        </div>
      ) : (
        <div className="flex flex-wrap gap-2">
          <Button size="sm" variant="secondary" icon={<Wand2 className="size-4" />} disabled={disabled} onClick={() => setStudio(true)}>
            Image studio
          </Button>
          <Button
            size="sm"
            variant="ghost"
            icon={<RefreshCw className="size-4" />}
            disabled={disabled || drawn === 0}
            loading={redrawAll.isPending}
            onClick={() => setConfirm(true)}
          >
            Redraw all images
          </Button>
        </div>
      )}
      {failure && <Notice tone="error">{failure}</Notice>}
      {textNote && !jobId && (
        <Notice tone={textNote.tone} title={textNote.tone === 'success' ? 'Text updated to match' : undefined}>
          {textNote.text}
        </Notice>
      )}
      {undoRevision !== null && !jobId && (
        <p className="text-xs text-muted" aria-label="Undo">
          Charts switched.{' '}
          <button
            type="button"
            className="inline-flex items-center gap-0.5 font-semibold underline"
            onClick={undoSwitch}
            disabled={restoreRevision.isPending}
            title="Bring back the charts, their code and the text as they were before the switch"
          >
            <Undo2 className="size-3" aria-hidden />
            Undo
          </button>
        </p>
      )}
      {restoreRevision.error && <Notice tone="error">{errorText(restoreRevision.error)}</Notice>}
      {redrawAll.error && <Notice tone="error">{errorText(redrawAll.error)}</Notice>}

      <ImageStudio open={studio} onClose={() => setStudio(false)} project={project} onStarted={start} running={!!jobId} />

      <Dialog open={confirm} onClose={() => setConfirm(false)} title={`Redraw all ${drawn} ${drawn === 1 ? 'image' : 'images'}?`}>
        <div className="space-y-4">
          <p className="text-sm">
            Every image Claude drew is drawn again, keeping its idea and taking the current look. Uploads and hands-on charts stay as they are. Earlier versions
            stay under Versions on each image.
          </p>
          <div className="flex flex-wrap gap-2">
            <Button
              variant="flame"
              icon={<RefreshCw className="size-4" />}
              onClick={() => {
                setConfirm(false)
                redraw()
              }}
            >
              Redraw {drawn} {drawn === 1 ? 'image' : 'images'}
            </Button>
            <Button variant="secondary" onClick={() => setConfirm(false)}>
              Cancel
            </Button>
          </div>
        </div>
      </Dialog>

      <Dialog open={open} onClose={() => setOpen(false)} title="Image brand kit">
        <div className="space-y-5">
          <BrandKitFields kit={kit} onChange={setKit} idPrefix="post-" personaStyle={persona?.visual_style} />
          {update.error && <Notice tone="error">{errorText(update.error)}</Notice>}
          <div className="flex flex-wrap gap-2">
            <Button variant="flame" icon={<RefreshCw className="size-4" />} loading={update.isPending} onClick={() => save(true)}>
              Save and redraw images
            </Button>
            <Button variant="secondary" loading={update.isPending} onClick={() => save(false)}>
              Save only
            </Button>
          </div>
          <p className="text-xs text-muted">Redrawing keeps each image&rsquo;s idea and gives it the new look. Earlier versions stay under Versions.</p>
        </div>
      </Dialog>
    </Card>
  )
}
