import {
  Activity,
  AreaChart,
  BarChart3,
  BarChartHorizontal,
  DonutIcon,
  Gauge,
  PieChart,
  ScatterChart,
  Table2,
} from 'lucide-react'
import type { LucideIcon } from 'lucide-react'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { WIDGET_TYPES } from '@/features/dashboards/builder/config-utils'
import type { Visualization } from '@/features/dashboards/types'

const ICONS: Record<Visualization, LucideIcon> = {
  kpi: Gauge,
  bar: BarChart3,
  horizontal_bar: BarChartHorizontal,
  line: Activity,
  area: AreaChart,
  pie: PieChart,
  donut: DonutIcon,
  scatter: ScatterChart,
  table: Table2,
}

/** The widget types that exist in NexaBI; choosing one opens its configuration. */
export function AddWidgetPanel({
  onChoose,
  onClose,
}: {
  onChoose: (viz: Visualization) => void
  onClose: () => void
}) {
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="max-w-2xl">
        <DialogHeader>
          <DialogTitle>Add widget</DialogTitle>
          <DialogDescription>
            Choose what to show. You will configure its data next.
          </DialogDescription>
        </DialogHeader>
        <ul className="grid gap-2 sm:grid-cols-2" aria-label="Widget types">
          {WIDGET_TYPES.map((t) => {
            const Icon = ICONS[t.viz]
            return (
              <li key={t.viz}>
                <button
                  type="button"
                  onClick={() => onChoose(t.viz)}
                  className="flex w-full items-start gap-3 rounded-lg border bg-card p-3 text-left transition-colors hover:border-primary hover:bg-accent focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none"
                >
                  <span className="rounded-md bg-primary/10 p-2 text-primary">
                    <Icon className="size-5" aria-hidden="true" />
                  </span>
                  <span>
                    <span className="block text-sm font-medium">{t.label}</span>
                    <span className="block text-xs text-muted-foreground">{t.description}</span>
                  </span>
                </button>
              </li>
            )
          })}
        </ul>
      </DialogContent>
    </Dialog>
  )
}
