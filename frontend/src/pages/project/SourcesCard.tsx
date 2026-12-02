import { AlertTriangle, FileText, FolderOpen, GitBranch, Globe, Image as ImageIcon } from 'lucide-react'

import type { PostSourceOut } from '../../api/types.gen'
import { Button, Card } from '../../components/ui'
import { KIND_LABELS, ROLES, skippedText, type SourceKind } from '../../lib/sources'

const ICONS: Record<SourceKind, typeof Globe> = { github: GitBranch, folder: FolderOpen, web: Globe, text: FileText, image: ImageIcon }

/** What the post was written from: each source, what was read from it, and what was skipped. */
export function SourcesCard({ sources, onEdit, disabled }: { sources: PostSourceOut[]; onEdit: () => void; disabled?: boolean }) {
  if (!sources.length) return null
  return (
    <Card className="space-y-3">
      <div className="flex items-start justify-between gap-2">
        <div>
          <h2 className="font-bold">What this post is about</h2>
          <p className="text-sm text-muted">Read again each time you regenerate; the post is checked against it.</p>
        </div>
        <Button size="sm" variant="ghost" onClick={onEdit} disabled={disabled}>
          Edit
        </Button>
      </div>
      <ul className="space-y-3">
        {sources.map((s) => {
          const Icon = ICONS[s.kind]
          const skipped = skippedText(s.skipped)
          const role = ROLES.find(([value]) => value === s.role)?.[1]
          return (
            <li key={s.id} className="space-y-1 text-sm">
              <p className="flex items-center gap-2 font-semibold">
                <Icon className="size-4 shrink-0 text-accent" aria-hidden />
                <span className="min-w-0 truncate" title={s.ref || s.label}>
                  {s.label}
                </span>
              </p>
              <p className="text-xs text-muted">
                {KIND_LABELS[s.kind]}
                {s.role !== 'auto' && role ? ` · ${role}` : ''}
              </p>
              {s.summary && <p className="text-muted">{s.summary}</p>}
              {s.status === 'error' && s.error && (
                <p className="flex items-start gap-1.5 text-danger" role="alert">
                  <AlertTriangle className="mt-0.5 size-4 shrink-0" aria-hidden />
                  {s.error}
                </p>
              )}
              {s.warning && <p className="text-xs text-muted">{s.warning}</p>}
              {(s.files_read?.length ?? 0) > 0 && (
                <details className="text-xs text-muted">
                  <summary className="cursor-pointer font-semibold">
                    {s.files_read?.length} file{s.files_read?.length === 1 ? '' : 's'} read{skipped ? ` · skipped: ${skipped}` : ''}
                    {s.redacted ? ` · ${s.redacted} key-like value${s.redacted === 1 ? '' : 's'} blanked` : ''}
                  </summary>
                  <ul className="mt-1 max-h-40 overflow-auto font-mono">
                    {s.files_read?.map((file) => (
                      <li key={file} className="truncate" title={file}>
                        {file}
                      </li>
                    ))}
                  </ul>
                </details>
              )}
            </li>
          )
        })}
      </ul>
    </Card>
  )
}
