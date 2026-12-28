import { FilterX, RotateCcw, X } from 'lucide-react'
import { Button } from '@/components/ui/button'
import type { DraftWidget } from '@/features/dashboards/builder/editor-state'
import { FilterControl } from '@/features/dashboards/builder/filter-control'
import {
  hasActiveFilters,
  type CrossSelection,
  type Interaction,
} from '@/features/dashboards/builder/interaction'
import type { FilterDefinition, FilterValue } from '@/features/dashboards/types'

/**
 * Filters that apply on the current page plus the active cross-filter selections.
 * Which widgets a filter really changes is decided by the server and shown on each widget.
 */
export function FilterBar({
  defs,
  widgets,
  pageId,
  interaction,
  onChange,
  onClear,
  onResetFilters,
  onClearCrossValue,
  onClearCross,
  onResetAll,
}: {
  defs: FilterDefinition[]
  widgets: DraftWidget[]
  pageId: string
  interaction: Interaction
  onChange: (id: string, v: FilterValue) => void
  onClear: (id: string) => void
  onResetFilters: () => void
  onClearCrossValue: (widgetId: string, value: string | null) => void
  onClearCross: () => void
  onResetAll: () => void
}) {
  const shown = defs.filter(
    (d) =>
      d.scope === 'dashboard' ||
      (d.scope === 'page' && d.page_id === pageId) ||
      (d.scope === 'widget' && widgets.some((w) => w.id === d.widget_id)),
  )
  const anyActive = hasActiveFilters(defs, interaction)
  if (shown.length === 0 && interaction.cross.length === 0) return null
  const titleOf = (id: string) => widgets.find((w) => w.id === id)?.title
  return (
    <div className="space-y-2 rounded-xl border bg-card p-3 shadow-card" data-testid="filter-bar">
      {shown.length > 0 && (
        <div className="flex flex-wrap items-end gap-3">
          {shown.map((d) => (
            <FilterControl
              key={d.id}
              def={d}
              interaction={interaction}
              onChange={onChange}
              onClear={onClear}
              suffix={
                d.scope === 'widget'
                  ? `on ${titleOf(d.widget_id ?? '') ?? 'widget'}`
                  : d.scope === 'page'
                    ? 'this page'
                    : undefined
              }
            />
          ))}
          <Button
            type="button"
            variant="ghost"
            size="sm"
            onClick={onResetFilters}
            title="Restore each filter to its saved default"
          >
            <RotateCcw className="size-4" /> Reset filters
          </Button>
        </div>
      )}
      <CrossFilterController
        selections={interaction.cross}
        onClearValue={onClearCrossValue}
        onClearAll={onClearCross}
      />
      {anyActive && (
        <div className="flex justify-end">
          <Button type="button" variant="outline" size="sm" onClick={onResetAll}>
            <FilterX className="size-4" /> Reset all
          </Button>
        </div>
      )}
    </div>
  )
}

/** Chips for the categories selected by clicking charts; each can be removed on its own. */
export function CrossFilterController({
  selections,
  onClearValue,
  onClearAll,
}: {
  selections: CrossSelection[]
  onClearValue: (widgetId: string, value: string | null) => void
  onClearAll: () => void
}) {
  if (selections.length === 0) return null
  return (
    <div className="flex flex-wrap items-center gap-2" role="status" data-testid="cross-filters">
      <span className="text-xs text-muted-foreground">Selected in charts:</span>
      {selections.flatMap((s) =>
        s.values.map((v) => (
          <span
            key={`${s.widgetId}:${v ?? '__empty'}`}
            className="inline-flex items-center gap-1 rounded-full border bg-accent px-2 py-0.5 text-xs"
          >
            {s.fieldName}: {v ?? '(empty)'}
            <button
              type="button"
              aria-label={`Remove ${s.fieldName} ${v ?? '(empty)'} selection`}
              onClick={() => onClearValue(s.widgetId, v)}
              className="rounded-full hover:text-destructive"
            >
              <X className="size-3" />
            </button>
          </span>
        )),
      )}
      <button type="button" className="text-xs font-medium underline" onClick={onClearAll}>
        Clear selections
      </button>
    </div>
  )
}
