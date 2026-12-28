import { rangeProblem } from '@/features/dashboards/builder/filter-utils'
import type {
  DrillState,
  FilterDefinition,
  FilterSelection,
  FilterType,
  FilterValue,
  SelectionKind,
} from '@/features/dashboards/types'

/**
 * Runtime interaction state (filter values, cross-filter clicks, drill position).
 * It is deliberately separate from the saved dashboard configuration: it is never stored,
 * never part of undo/redo, and never changes what Save writes.
 */
export interface CrossSelection {
  widgetId: string
  pageId: string
  worksheetId: string
  fieldId: string
  fieldName: string
  values: (string | null)[]
}

export interface Interaction {
  /** Overrides of a filter's saved default (an empty object means "cleared"). */
  filterValues: Record<string, FilterValue>
  cross: CrossSelection[]
  drills: Record<string, (string | null)[]>
}

export const emptyInteraction = (): Interaction => ({ filterValues: {}, cross: [], drills: {} })

export const KIND_OF: Record<FilterType, SelectionKind> = {
  select: 'values',
  multi_select: 'values',
  text: 'text',
  date_range: 'date_range',
  numeric_range: 'numeric_range',
}

export function effectiveValue(def: FilterDefinition, it: Interaction): FilterValue {
  return it.filterValues[def.id] ?? def.default_value ?? {}
}

export function isActive(kind: SelectionKind, v: FilterValue): boolean {
  if (kind === 'values') return (v.values?.length ?? 0) > 0
  if (kind === 'text') return Boolean(v.text?.trim())
  if (kind === 'date_range') return Boolean(v.start || v.end)
  return Boolean(v.min) || Boolean(v.max)
}

export const filterIsActive = (def: FilterDefinition, it: Interaction) =>
  isActive(KIND_OF[def.filter_type], effectiveValue(def, it))

export function setFilterValue(it: Interaction, id: string, value: FilterValue): Interaction {
  return { ...it, filterValues: { ...it.filterValues, [id]: value } }
}
export const clearFilter = (it: Interaction, id: string) => setFilterValue(it, id, {})
export const resetFilter = (it: Interaction, id: string): Interaction => {
  const { [id]: _drop, ...rest } = it.filterValues
  void _drop
  return { ...it, filterValues: rest }
}
export const resetFilters = (it: Interaction): Interaction => ({ ...it, filterValues: {} })

// ------------------------------------------------------------------ cross-filter -------------
export function toggleCross(
  it: Interaction,
  src: Omit<CrossSelection, 'values'>,
  value: string | null,
): Interaction {
  const cur = it.cross.find((c) => c.widgetId === src.widgetId)
  if (!cur) return { ...it, cross: [...it.cross, { ...src, values: [value] }] }
  const has = cur.values.includes(value)
  const values = has ? cur.values.filter((v) => v !== value) : [...cur.values, value]
  return {
    ...it,
    cross: values.length
      ? it.cross.map((c) => (c === cur ? { ...cur, ...src, values } : c))
      : it.cross.filter((c) => c !== cur),
  }
}

export const clearCrossValue = (it: Interaction, widgetId: string, value: string | null) => {
  const cur = it.cross.find((c) => c.widgetId === widgetId)
  return cur ? toggleCross(it, cur, value) : it
}
export const clearCross = (it: Interaction, widgetId: string): Interaction => ({
  ...it,
  cross: it.cross.filter((c) => c.widgetId !== widgetId),
})
export const clearAllCross = (it: Interaction): Interaction => ({ ...it, cross: [] })
export const selectedValues = (it: Interaction, widgetId: string): (string | null)[] =>
  it.cross.find((c) => c.widgetId === widgetId)?.values ?? []

/** "Reset all": every filter back to its saved default, no cross selections, drills back to the top. */
export const resetAll = (): Interaction => emptyInteraction()

export function hasActiveFilters(defs: FilterDefinition[], it: Interaction): boolean {
  return it.cross.length > 0 || defs.some((d) => filterIsActive(d, it))
}

// ------------------------------------------------------------------ drill-down ---------------
export function drillInto(it: Interaction, widgetId: string, value: string | null): Interaction {
  return {
    ...clearCross(it, widgetId),
    drills: { ...it.drills, [widgetId]: [...(it.drills[widgetId] ?? []), value] },
  }
}
export function drillUp(it: Interaction, widgetId: string, toLevel?: number): Interaction {
  const cur = it.drills[widgetId] ?? []
  const keep = toLevel === undefined ? Math.max(0, cur.length - 1) : Math.max(0, toLevel)
  const { [widgetId]: _drop, ...rest } = it.drills
  void _drop
  return {
    ...clearCross(it, widgetId),
    drills: keep > 0 ? { ...rest, [widgetId]: cur.slice(0, keep) } : rest,
  }
}

// ------------------------------------------------------------------ requests -----------------
export function buildSelections(defs: FilterDefinition[], it: Interaction): FilterSelection[] {
  const out: FilterSelection[] = []
  for (const d of defs) {
    const kind = KIND_OF[d.filter_type]
    const value = effectiveValue(d, it)
    if (!d.worksheet_id || !isActive(kind, value) || rangeProblem(d.filter_type, value)) continue
    out.push({
      filter_id: d.id,
      origin: 'filter',
      scope: d.scope,
      page_id: d.page_id,
      widget_id: d.widget_id,
      worksheet_id: d.worksheet_id,
      field: { kind: 'column', id: d.column_id },
      kind,
      value,
    })
  }
  for (const c of it.cross) {
    out.push({
      origin: 'cross',
      scope: 'dashboard',
      worksheet_id: c.worksheetId,
      field: { kind: 'column', id: c.fieldId },
      kind: 'values',
      value: { values: c.values },
      source_widget_id: c.widgetId,
    })
  }
  return out
}

export const buildDrills = (it: Interaction): DrillState[] =>
  Object.entries(it.drills)
    .filter(([, v]) => v.length > 0)
    .map(([widget_id, values]) => ({ widget_id, values }))

/** Drop references to widgets/filters that no longer exist (after delete or undo). */
export function prune(
  it: Interaction,
  widgetIds: Set<string>,
  filterIds: Set<string>,
): Interaction {
  const cross = it.cross.filter((c) => widgetIds.has(c.widgetId))
  const drills = Object.fromEntries(Object.entries(it.drills).filter(([k]) => widgetIds.has(k)))
  const filterValues = Object.fromEntries(
    Object.entries(it.filterValues).filter(([k]) => filterIds.has(k)),
  )
  const same =
    cross.length === it.cross.length &&
    Object.keys(drills).length === Object.keys(it.drills).length &&
    Object.keys(filterValues).length === Object.keys(it.filterValues).length
  return same ? it : { filterValues, cross, drills }
}
