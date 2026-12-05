import type { FinalistOut } from '../../api/types.gen'
import { cx } from '../../lib/cx'
import { scoreLabel } from '../../lib/imageRoom'

/** The best few candidates of the image's last fresh run (or one picture per model after Compare models). Clicking
 * one shows it instead; no model is asked. */
export function FinalistStrip({ finalists, disabled, onPick }: { finalists: FinalistOut[]; disabled?: boolean; onPick: (index: number) => void }) {
  if (finalists.length < 2) return null
  const current = finalists.find((f) => f.current)
  // A model comparison (Redraw options -> Compare models): no scores, each labelled by who made it.
  const compared = finalists.every((f) => f.score == null)
  const shownLine = current?.reads_as ? `reads as ${current.reads_as}` : ''
  return (
    <div className="mt-3" aria-label="Finalists">
      <p className="mb-2 text-center text-xs text-muted">
        {compared ? `Side by side, one per model: pick the one you like.` : `The judge’s top ${finalists.length}: pick the one you like.`}
      </p>
      <div className="flex justify-center gap-2">
        {finalists.map((f) => (
          <button
            key={f.index}
            type="button"
            disabled={disabled || f.current}
            aria-pressed={f.current}
            aria-label={`Finalist ${f.index + 1}: ${f.label}`}
            title={[f.label, f.reads_as && `Reads as: ${f.reads_as}`, f.score != null && scoreLabel(f.score)].filter(Boolean).join('\n')}
            onClick={() => onPick(f.index)}
            className={cx(
              'w-24 overflow-hidden rounded-lg border-2 bg-sunken transition sm:w-28',
              f.current ? 'border-accent' : 'border-transparent opacity-80 hover:border-line hover:opacity-100',
            )}
          >
            <img src={f.url} alt="" className="aspect-video w-full object-contain" />
            {/* The score is visible text, not only a tooltip (touch screens have no hover). */}
            {f.score != null && <span className="block py-0.5 text-center text-[11px] text-muted tabular-nums">{scoreLabel(f.score)}</span>}
            {compared && f.label && <span className="block px-1 py-0.5 text-center text-[11px] leading-tight text-muted">{f.label}</span>}
          </button>
        ))}
      </div>
      {shownLine && <p className="mt-1 text-center text-xs text-muted">On show: {shownLine}</p>}
    </div>
  )
}
