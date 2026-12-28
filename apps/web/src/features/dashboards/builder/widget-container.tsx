import {
  AlertTriangle,
  ArrowDownToLine,
  ArrowUpToLine,
  GripVertical,
  Info,
  Settings2,
  Trash2,
  X,
} from 'lucide-react'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { isMissingKpi } from '@/features/dashboards/builder/missing-kpi'
import { DRAG_HANDLE } from '@/features/dashboards/builder/dashboard-canvas'
import type { DraftWidget } from '@/features/dashboards/builder/editor-state'
import type { TableQuery, WidgetResult } from '@/features/dashboards/types'
import { WidgetContent, WidgetError, WidgetSkeleton } from '@/features/dashboards/widgets'
import { cn } from '@/lib/utils'

export interface WidgetContainerProps {
  widget: DraftWidget
  result: WidgetResult | undefined
  loading: boolean
  editing: boolean
  selected: (string | null)[]
  tableQuery?: TableQuery
  onTableQuery: (widgetId: string, q: TableQuery) => void
  onSelectCategory: (
    widgetId: string,
    field: string,
    fieldName: string,
    value: string | null,
  ) => void
  onClearSelection: (widgetId: string) => void
  onDrillDown: (widgetId: string, value: string | null) => void
  onDrillUp: (widgetId: string, level?: number) => void
  onConfigure: (widgetId: string) => void
  onDelete: (widgetId: string) => void
  onDetails: (widgetId: string) => void
}

/** One widget: its toolbar (edit or view), filter/drill status, recovery actions and content. */
export function WidgetContainer(p: WidgetContainerProps) {
  const { widget: w, result: r } = p
  const failed = r?.status === 'error' || r?.status === 'unavailable'
  const missingKpi = isMissingKpi(w, r)
  const drill = r?.drill ?? null
  const applied = (r?.applied_filters ?? []).filter((f) => f.applied)
  const skipped = (r?.applied_filters ?? []).filter(
    (f) => !f.applied && f.origin === 'filter' && f.reason,
  )
  const canDrill = drill?.can_drill_down && p.selected.length === 1

  return (
    <section
      aria-label={w.title}
      data-testid="dashboard-widget"
      data-status={r?.status ?? 'loading'}
      className={cn(
        'flex h-full min-h-0 flex-col rounded-xl border bg-card p-3 shadow-card',
        p.editing && 'ring-1 ring-transparent hover:ring-primary/40',
        missingKpi && 'border-destructive/40',
      )}
    >
      <header className="mb-2 flex items-start justify-between gap-2">
        <div className="flex min-w-0 items-start gap-1">
          {p.editing && (
            <span
              className={cn(
                DRAG_HANDLE,
                'mt-0.5 cursor-grab text-muted-foreground active:cursor-grabbing',
              )}
              title="Drag to move"
              aria-hidden="true"
            >
              <GripVertical className="size-4" />
            </span>
          )}
          <div className="min-w-0">
            <h3 className="truncate text-sm font-medium" title={w.description || w.title}>
              {w.title}
            </h3>
            {applied.length > 0 && (
              <div className="mt-1 flex flex-wrap gap-1">
                {applied.map((f, i) => (
                  <Badge
                    key={i}
                    variant="default"
                    title={f.origin === 'cross' ? 'Cross-filter' : 'Filter'}
                  >
                    Filtered: {f.description}
                  </Badge>
                ))}
              </div>
            )}
            {skipped.map((f, i) => (
              <p key={i} className="mt-0.5 text-[11px] text-muted-foreground">
                Not filtered: {f.reason}
              </p>
            ))}
          </div>
        </div>
        <div className="flex shrink-0 items-center gap-0.5">
          {p.selected.length > 0 && (
            <Button
              variant="ghost"
              size="icon"
              aria-label={`Clear selection in ${w.title}`}
              onClick={() => p.onClearSelection(w.id)}
            >
              <X className="size-4" />
            </Button>
          )}
          {r && r.warnings.length > 0 && !failed && (
            <span title={r.warnings.map((x) => x.message).join('\n')}>
              <AlertTriangle
                className="size-4 text-warning"
                aria-label={`${r.warnings.length} warnings`}
              />
            </span>
          )}
          {r && (
            <Button
              variant="ghost"
              size="icon"
              aria-label={`Details for ${w.title}`}
              onClick={() => p.onDetails(w.id)}
            >
              <Info className="size-4" />
            </Button>
          )}
          {p.editing && (
            <>
              <Button
                variant="ghost"
                size="icon"
                aria-label={`Configure ${w.title}`}
                onClick={() => p.onConfigure(w.id)}
              >
                <Settings2 className="size-4" />
              </Button>
              <Button
                variant="ghost"
                size="icon"
                aria-label={`Delete ${w.title}`}
                onClick={() => p.onDelete(w.id)}
              >
                <Trash2 className="size-4" />
              </Button>
            </>
          )}
        </div>
      </header>

      {drill && (
        <nav
          aria-label={`Drill path for ${w.title}`}
          data-testid="drill-path"
          className="mb-1 flex flex-wrap items-center gap-1 text-xs"
        >
          {drill.levels.slice(0, drill.level + 1).map((name, i) => (
            <span key={i} className="flex items-center gap-1">
              {i > 0 && <span aria-hidden="true">›</span>}
              {i < drill.level ? (
                <button
                  type="button"
                  className="rounded px-1 text-primary underline-offset-2 hover:underline"
                  onClick={() => p.onDrillUp(w.id, i)}
                >
                  {drill.levels[i]}: {drill.values[i] ?? '(empty)'}
                </button>
              ) : (
                <b aria-current="step">{name}</b>
              )}
            </span>
          ))}
          {drill.level > 0 && (
            <Button
              variant="ghost"
              size="sm"
              className="h-6 px-1.5"
              onClick={() => p.onDrillUp(w.id)}
            >
              <ArrowUpToLine className="size-3.5" /> Up one level
            </Button>
          )}
          {drill.can_drill_down &&
            (canDrill ? (
              <Button
                variant="outline"
                size="sm"
                className="h-6 px-1.5"
                onClick={() => p.onDrillDown(w.id, p.selected[0] ?? null)}
              >
                <ArrowDownToLine className="size-3.5" /> Drill into {p.selected[0] ?? '(empty)'} →{' '}
                {drill.next_level}
              </Button>
            ) : (
              <span className="text-muted-foreground">
                Select one category to drill into {drill.next_level}
              </span>
            ))}
        </nav>
      )}

      <div className="min-h-0 flex-1">
        {!r ? (
          p.loading ? (
            <WidgetSkeleton title={w.title} />
          ) : (
            <p className="text-sm text-muted-foreground">No result yet.</p>
          )
        ) : missingKpi ? (
          <MissingKpi
            widget={w}
            result={r}
            editing={p.editing}
            onConfigure={p.onConfigure}
            onDelete={p.onDelete}
          />
        ) : failed ? (
          <WidgetError result={r} />
        ) : (
          <WidgetContent
            model={{
              id: w.id,
              title: w.title,
              description: w.description,
              visualization_type: w.visualization_type,
              configuration: w.configuration,
              source_worksheet_id: w.source_worksheet_id,
            }}
            result={r}
            selected={p.selected}
            onSelectCategory={p.onSelectCategory}
            tableQuery={p.tableQuery}
            onTableQuery={p.onTableQuery}
            loading={p.loading}
          />
        )}
      </div>
    </section>
  )
}

/** The saved KPI is gone: say so, show no value, and offer a replacement or removal. */
function MissingKpi({
  widget,
  result,
  editing,
  onConfigure,
  onDelete,
}: {
  widget: DraftWidget
  result: WidgetResult
  editing: boolean
  onConfigure: (id: string) => void
  onDelete: (id: string) => void
}) {
  return (
    <div
      role="alert"
      data-testid="missing-kpi"
      className="flex h-full flex-col justify-center gap-2 text-sm"
    >
      <p className="flex items-center gap-1.5 font-medium text-destructive">
        <AlertTriangle className="size-4" /> KPI no longer available
      </p>
      <p className="text-muted-foreground">
        {result.message} This widget depends on a saved KPI definition; no value is shown until you
        choose a replacement. The rest of the dashboard is unaffected.
      </p>
      {editing ? (
        <div className="flex flex-wrap gap-2">
          <Button size="sm" onClick={() => onConfigure(widget.id)}>
            Choose replacement KPI
          </Button>
          <Button size="sm" variant="outline" onClick={() => onDelete(widget.id)}>
            Remove widget
          </Button>
        </div>
      ) : (
        <p className="text-xs text-muted-foreground">
          Switch to edit mode to replace or remove it.
        </p>
      )}
    </div>
  )
}
