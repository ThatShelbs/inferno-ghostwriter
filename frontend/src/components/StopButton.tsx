import { Square } from 'lucide-react'

import { errorText } from '../api/client'
import { useStopJob } from '../api/hooks'
import { Button } from './ui'

/** Stops a running job. The page that follows the job hears how it ended, so nothing else is needed here. */
export function StopButton({
  jobId,
  label = 'Stop',
  title = 'Stop this. What is already finished is kept.',
  question,
  className,
}: {
  jobId: string
  label?: string
  title?: string
  /** Asked first, when stopping gives something up. */
  question?: string
  className?: string
}) {
  const stop = useStopJob()
  return (
    <span className={className}>
      <Button
        size="sm"
        variant="secondary"
        icon={<Square className="size-3.5 fill-current" aria-hidden />}
        // Stopping takes a moment (the job tidies up); the button stays busy until the page moves on.
        loading={stop.isPending || stop.isSuccess}
        title={title}
        onClick={() => {
          if (!question || confirm(question)) stop.mutate(jobId)
        }}
      >
        {stop.isPending || stop.isSuccess ? 'Stopping…' : label}
      </Button>
      {stop.error && (
        <span role="alert" className="mt-1 block text-xs text-danger">
          {errorText(stop.error)}
        </span>
      )}
    </span>
  )
}
