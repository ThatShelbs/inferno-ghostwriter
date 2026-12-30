import { Notice } from '../../components/ui'

interface Change {
  before: string
  after: string
}

interface Left {
  quote: string
  reason: string
}

const passages = (n: number) => `${n} passage${n === 1 ? '' : 's'}`

/** What Humanize all did: the score before and after, every rewrite, and the passages it left alone and why. */
export function HumanizeResult({ result }: { result: Record<string, unknown> }) {
  const before = Number(result.score_before ?? 0)
  const after = Number(result.score_after ?? 0)
  const changes = (result.changes as Change[] | undefined) ?? []
  const left = (result.left as Left[] | undefined) ?? []
  const error = String(result.error ?? '')

  return (
    <Notice
      tone={error ? 'warn' : 'success'}
      title={
        changes.length
          ? `Humanized ${passages(changes.length)}: ${before} → ${after} out of 100`
          : left.length
            ? `Kept your post as it is (${after} out of 100)`
            : `Nothing to humanize (${after} out of 100)`
      }
    >
      <p>
        {changes.length
          ? 'Every rewrite was checked before it was kept. Read them through: details in them may be invented. Not quite right? Use “Undo last change”.'
          : left.length
            ? 'No version read more like you than what you have.'
            : 'The checks found no passage worth rewriting.'}
      </p>
      {error && <p className="mt-1">Some passages were skipped: {error}</p>}
      {changes.length > 0 && (
        <details className="mt-2">
          <summary className="cursor-pointer font-semibold">See what changed</summary>
          <ul className="mt-2 space-y-3">
            {changes.map((change, i) => (
              <li key={i} className="space-y-1 border-l-4 border-accent pl-3">
                <p className="whitespace-pre-wrap text-muted">
                  <span className="font-semibold">Before:</span> {change.before}
                </p>
                <p className="whitespace-pre-wrap">
                  <span className="font-semibold">After:</span> {change.after}
                </p>
              </li>
            ))}
          </ul>
        </details>
      )}
      {left.length > 0 && (
        <details className="mt-2">
          <summary className="cursor-pointer font-semibold">{passages(left.length)} left as they were</summary>
          <ul className="mt-2 space-y-2">
            {left.map((item) => (
              <li key={item.quote}>
                <blockquote className="line-clamp-2 border-l-4 border-line pl-3 italic">{item.quote}</blockquote>
                <p className="text-xs text-muted">Last try: {item.reason}.</p>
              </li>
            ))}
          </ul>
        </details>
      )}
    </Notice>
  )
}
