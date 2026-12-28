import { EyeOff } from 'lucide-react'
import { Badge } from '@/components/ui/badge'
import { useUpdateSelection } from '@/features/worksheets/api'
import type { Worksheet } from '@/features/worksheets/types'
import { toast } from '@/lib/toast-store'
import { cn } from '@/lib/utils'

export function WorksheetNav({
  worksheets,
  activeId,
  onSelect,
}: {
  worksheets: Worksheet[]
  activeId: string | null
  onSelect: (id: string) => void
}) {
  const selection = useUpdateSelection()
  return (
    <nav aria-label="Worksheets" className="space-y-1">
      <h2 className="px-2 pb-1 text-xs font-semibold tracking-wide text-muted-foreground uppercase">
        Worksheets ({worksheets.length})
      </h2>
      {worksheets.map((w) => {
        const active = w.id === activeId
        return (
          <div
            key={w.id}
            className={cn(
              'flex items-start gap-2 rounded-lg border px-2 py-2',
              active ? 'border-primary bg-primary/5' : 'border-transparent hover:bg-muted/50',
            )}
          >
            <input
              type="checkbox"
              className="mt-1"
              checked={w.is_selected}
              disabled={w.status === 'empty' || selection.isPending}
              aria-label={`Include ${w.name} in analysis`}
              onChange={(e) =>
                selection.mutate(
                  { id: w.id, selected: e.target.checked },
                  { onError: () => toast.error('Could not update the worksheet selection.') },
                )
              }
            />
            <button
              type="button"
              onClick={() => onSelect(w.id)}
              aria-current={active ? 'true' : undefined}
              className="min-w-0 flex-1 text-left"
            >
              <span className="block truncate text-sm font-medium">{w.name}</span>
              <span className="block text-xs text-muted-foreground">
                {w.status === 'processed'
                  ? `${w.total_rows.toLocaleString()} ${w.total_rows === 1 ? 'row' : 'rows'} × ${w.total_columns} ${w.total_columns === 1 ? 'col' : 'cols'}`
                  : w.status === 'empty'
                    ? 'No data'
                    : w.status === 'failed'
                      ? 'Could not be read'
                      : 'Pending'}
              </span>
              <span className="mt-1 flex flex-wrap gap-1">
                {w.is_hidden && (
                  <Badge variant="outline">
                    <EyeOff className="size-3" /> Hidden
                  </Badge>
                )}
                {w.status === 'empty' && <Badge variant="outline">Empty</Badge>}
                {w.status === 'failed' && <Badge variant="warning">Failed</Badge>}
                {w.needs_header_confirmation && <Badge variant="warning">Check header</Badge>}
              </span>
            </button>
          </div>
        )
      })}
    </nav>
  )
}
