import type { RepoFigureOut } from '../../api/types.gen'
import { Dialog } from '../../components/ui'
import { cx } from '../../lib/cx'
import { notebookName } from '../../lib/repos'

/** Pick another of the repository's figures for this image (the post's own figures come first). */
export function RepoFigureDialog({
  figures,
  current,
  pending,
  onPick,
  onClose,
}: {
  figures: RepoFigureOut[]
  current: string
  pending: boolean
  onPick: (asset: string) => void
  onClose: () => void
}) {
  return (
    <Dialog open onClose={onClose} title="Swap repo figure" wide>
      <p className="mb-3 text-sm text-muted">
        The figure is placed as it is, credited to the repository; the text around it is matched to what it shows. Undo brings the old picture back.
      </p>
      <div className="grid max-h-[60vh] grid-cols-2 gap-3 overflow-y-auto sm:grid-cols-3">
        {figures.map((figure) => {
          const shown = figure.id === current
          return (
            <button
              key={figure.id}
              type="button"
              disabled={pending || shown}
              onClick={() => onPick(figure.id)}
              className={cx(
                'overflow-hidden rounded-lg border bg-white text-left disabled:cursor-default',
                shown ? 'border-accent' : 'border-line hover:border-accent',
              )}
            >
              <img
                src={figure.url}
                alt={figure.alt || figure.context || 'Figure from the repository'}
                className="aspect-[4/3] w-full object-contain"
                loading="lazy"
              />
              <span className="block truncate bg-surface px-2 py-1 text-xs text-muted">
                {shown ? 'On show · ' : ''}
                {figure.notebook ? notebookName(figure.notebook) : notebookName(figure.id)}
              </span>
            </button>
          )
        })}
      </div>
    </Dialog>
  )
}
