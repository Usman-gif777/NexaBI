import type { CatalogField } from '@/features/calculations/types'
import type { DraftWidget } from '@/features/dashboards/builder/editor-state'
import type {
  Layout,
  MeasureSpec,
  Purpose,
  SourceDefinition,
  Visualization,
} from '@/features/dashboards/types'
import { GRID_COLUMNS } from '@/features/dashboards/types'

export const CHART_TYPES: Visualization[] = [
  'bar',
  'horizontal_bar',
  'line',
  'area',
  'pie',
  'donut',
  'scatter',
  'table',
]
export const DRILL_VISUALIZATIONS: Visualization[] = [
  'bar',
  'horizontal_bar',
  'pie',
  'donut',
  'table',
]
export const MAX_MEASURES = 4
export const MAX_DRILL_LEVELS = 3

export const WIDGET_TYPES: {
  viz: Visualization
  label: string
  description: string
}[] = [
  { viz: 'kpi', label: 'KPI', description: 'One headline number from a saved KPI definition.' },
  { viz: 'bar', label: 'Bar chart', description: 'Compare values across categories.' },
  {
    viz: 'horizontal_bar',
    label: 'Horizontal bar',
    description: 'Compare categories with long names.',
  },
  { viz: 'line', label: 'Line chart', description: 'Show change over time.' },
  {
    viz: 'area',
    label: 'Area chart',
    description: 'Show change over time with emphasis on volume.',
  },
  { viz: 'pie', label: 'Pie chart', description: 'Show parts of a whole (few categories).' },
  { viz: 'donut', label: 'Donut chart', description: 'Parts of a whole with a centre hole.' },
  { viz: 'scatter', label: 'Scatter plot', description: 'Compare two measures per category.' },
  { viz: 'table', label: 'Table', description: 'A summary by category, or the detailed records.' },
]

export const purposeOf = (v: Visualization): Purpose =>
  v === 'scatter'
    ? 'compare_measures'
    : v === 'line' || v === 'area'
      ? 'change_over_time'
      : v === 'pie' || v === 'donut'
        ? 'proportions'
        : v === 'table'
          ? 'detailed_records'
          : 'compare_categories'

const DEFAULT_LIMITS: Partial<Record<Visualization, number>> = {
  bar: 12,
  horizontal_bar: 20,
  pie: 12,
  donut: 12,
  scatter: 50,
}

/** Mirrors the server's generation defaults for sorting and limits. */
export function defaultOrdering(viz: Visualization, dateGrain: string | null | undefined) {
  const series = viz === 'line' || viz === 'area'
  const byKey = series || Boolean(dateGrain)
  return {
    sort_by: (byKey ? 'key' : 'value') as 'key' | 'value',
    sort_dir: (byKey ? 'asc' : 'desc') as 'asc' | 'desc',
    limit: dateGrain ? 366 : (DEFAULT_LIMITS[viz] ?? 20),
  }
}

export const isDateField = (f: Pick<CatalogField, 'data_type'> | undefined) =>
  f?.data_type === 'date' || f?.data_type === 'datetime'

export function emptyAggregation(viz: Visualization): SourceDefinition {
  return {
    type: 'aggregation',
    measures: [],
    dimension: null,
    date_grain: null,
    drill_path: [],
    ...defaultOrdering(viz, null),
  }
}

/** Switching visualization keeps the data selection and refreshes the ordering defaults. */
export function withVisualization(w: DraftWidget, viz: Visualization): DraftWidget {
  const s = w.source_definition
  if (s.type !== 'aggregation') return { ...w, visualization_type: viz }
  const keepsDrill = DRILL_VISUALIZATIONS.includes(viz)
  return {
    ...w,
    visualization_type: viz,
    source_definition: {
      ...s,
      ...defaultOrdering(viz, s.date_grain),
      drill_path: keepsDrill ? (s.drill_path ?? []) : [],
    },
  }
}

export const measureKey = (m: MeasureSpec) => `${m.field?.id ?? 'records'}:${m.aggregation}`

/** The minimum a widget needs before its configuration can be applied (the server validates the rest). */
export function readiness(w: DraftWidget): string | null {
  if (!w.title.trim()) return 'Give the widget a title.'
  const s = w.source_definition
  if (s.type === 'kpi') return s.kpi_id ? null : 'Choose a KPI.'
  if (s.type === 'records') return s.column_ids.length ? null : 'Choose at least one column.'
  if (s.measures.length === 0) return 'Choose at least one measure.'
  if (w.visualization_type === 'scatter' && s.measures.length < 2)
    return 'A scatter plot needs two measures.'
  if (!s.dimension) return 'Choose a dimension (the categories).'
  if (!w.source_worksheet_id) return 'Choose a worksheet.'
  return null
}

export function layoutProblem(l: Layout, others: Layout[]): string | null {
  const ints = [l.x, l.y, l.w, l.h, l.min_w ?? 1, l.min_h ?? 1]
  if (ints.some((n) => !Number.isInteger(n) || n < 0))
    return 'Position and size must be whole numbers.'
  if (l.w < 1 || l.h < 1) return 'Width and height must be at least 1.'
  if (l.x + l.w > GRID_COLUMNS) return `The widget must fit within ${GRID_COLUMNS} columns.`
  if (l.h > 12) return 'Height can be at most 12 rows.'
  if ((l.min_w ?? 1) > l.w || (l.min_h ?? 1) > l.h)
    return 'The minimum size cannot exceed the size.'
  const clash = others.some(
    (o) => l.x < o.x + o.w && o.x < l.x + l.w && l.y < o.y + o.h && o.y < l.y + l.h,
  )
  return clash ? 'This position overlaps another widget on the page.' : null
}
