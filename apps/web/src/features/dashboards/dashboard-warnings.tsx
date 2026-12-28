import { AlertTriangle, XCircle } from 'lucide-react'
import type { DashboardWarning } from '@/features/dashboards/types'

export function DashboardWarnings({ warnings }: { warnings: DashboardWarning[] }) {
  if (warnings.length === 0) return null
  const errors = warnings.filter((w) => w.severity === 'error')
  const others = warnings.filter((w) => w.severity === 'warning')
  // Identical messages (for example the same truncation notice on several widgets) are grouped.
  const grouped = new Map<string, { message: string; widgets: string[] }>()
  for (const w of others) {
    const g = grouped.get(w.message) ?? { message: w.message, widgets: [] }
    g.widgets.push(w.widget_title)
    grouped.set(w.message, g)
  }
  return (
    <div className="space-y-2" data-testid="dashboard-warnings">
      {errors.length > 0 && (
        <div
          role="alert"
          className="rounded-lg border border-destructive/30 bg-destructive/5 p-3 text-sm"
        >
          <p className="flex items-center gap-1.5 font-medium text-destructive">
            <XCircle className="size-4" />
            {errors.length} {errors.length === 1 ? 'widget' : 'widgets'} could not be calculated
          </p>
          <ul className="mt-1 list-disc space-y-0.5 pl-6 text-muted-foreground">
            {errors.map((e) => (
              <li key={e.widget_id}>
                <b className="text-foreground">{e.widget_title}</b>: {e.message}
              </li>
            ))}
          </ul>
        </div>
      )}
      {grouped.size > 0 && (
        <div
          role="status"
          className="rounded-lg border border-warning/40 bg-warning/10 p-3 text-sm"
        >
          <p className="flex items-center gap-1.5 font-medium">
            <AlertTriangle className="size-4 text-warning" />
            Data warnings
          </p>
          <ul className="mt-1 list-disc space-y-0.5 pl-6 text-muted-foreground">
            {[...grouped.values()].map((g) => (
              <li key={g.message}>
                {g.message} <span className="text-xs">({g.widgets.join(', ')})</span>
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  )
}
