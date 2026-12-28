import { AlertTriangle, CheckCircle2, Loader2, CircleDot } from 'lucide-react'
import type { SaveStatus } from '@/features/dashboards/builder/use-dashboard-editor'
import { formatDateTime } from '@/lib/utils'

export function SaveStatusIndicator({
  dirty,
  status,
  savedAt,
}: {
  dirty: boolean
  status: SaveStatus
  savedAt: string | null
}) {
  let icon = <CheckCircle2 className="size-4 text-success" aria-hidden="true" />
  let text = savedAt ? `Saved ${formatDateTime(savedAt)}` : 'All changes saved'
  if (status === 'saving') {
    icon = <Loader2 className="size-4 animate-spin" aria-hidden="true" />
    text = 'Saving…'
  } else if (status === 'conflict') {
    icon = <AlertTriangle className="size-4 text-destructive" aria-hidden="true" />
    text = 'Not saved — changed elsewhere'
  } else if (status === 'error') {
    icon = <AlertTriangle className="size-4 text-destructive" aria-hidden="true" />
    text = 'Save failed'
  } else if (dirty) {
    icon = <CircleDot className="size-4 text-warning" aria-hidden="true" />
    text = 'Unsaved changes'
  }
  return (
    <span
      role="status"
      data-testid="save-status"
      className="inline-flex items-center gap-1.5 text-xs text-muted-foreground"
    >
      {icon}
      {text}
    </span>
  )
}
