import type { FieldRef, Trace, Counts, Warning } from '@/features/calculations/types'

export type Visualization =
  'kpi' | 'bar' | 'horizontal_bar' | 'line' | 'area' | 'pie' | 'donut' | 'scatter' | 'table'
export type Purpose =
  | 'single_metric'
  | 'compare_categories'
  | 'change_over_time'
  | 'proportions'
  | 'compare_measures'
  | 'detailed_records'
export type DashboardStatus = 'draft' | 'published'
export type LayoutPreset = 'standard' | 'compact'

export const GRID_COLUMNS = 12

export interface MeasureSpec {
  field?: FieldRef | null
  aggregation: string
  label?: string | null
}

export type SourceDefinition =
  | { type: 'kpi'; kpi_id: string }
  | {
      type: 'aggregation'
      measures: MeasureSpec[]
      dimension?: FieldRef | null
      date_grain?: string | null
      sort_by?: 'key' | 'value'
      sort_dir?: 'asc' | 'desc'
      limit?: number
      /** User-configured drill hierarchy: levels are [dimension, ...drill_path]. */
      drill_path?: FieldRef[]
    }
  | { type: 'records'; column_ids: string[] }

export type NumberStyle = 'auto' | 'number' | 'currency' | 'percent'

/** Display formatting only; the server applies it to the engine's exact value. */
export interface NumberFormat {
  style: NumberStyle
  decimals: number | null
  currency: string | null
  thousands: boolean
}

export const DEFAULT_NUMBER_FORMAT: NumberFormat = {
  style: 'auto',
  decimals: null,
  currency: null,
  thousands: true,
}

export interface WidgetConfiguration {
  number_format?: NumberFormat
  show_legend: boolean
  show_labels: boolean
  show_tooltip: boolean
  smooth: boolean
  x_axis_title?: string | null
  y_axis_title?: string | null
  table_page_size: number
}

export interface Layout {
  x: number
  y: number
  w: number
  h: number
  min_w?: number
  min_h?: number
}

export interface WidgetBody {
  title: string
  description?: string
  visualization_type: Visualization
  source_worksheet_id?: string | null
  source_definition: SourceDefinition
  configuration?: Partial<WidgetConfiguration>
  layout_configuration?: Layout | null
}

export interface DashboardWidgetModel {
  id: string
  dashboard_page_id: string
  title: string
  description: string
  widget_type: string
  visualization_type: Visualization
  configuration: WidgetConfiguration
  layout_configuration: Layout
  source_worksheet_id: string | null
  source_definition: SourceDefinition
  position: number
}

export interface DashboardPageModel {
  id: string
  dashboard_id: string
  name: string
  description: string
  position: number
  widgets: DashboardWidgetModel[]
}

export interface DashboardSummary {
  id: string
  project_id: string
  project_name: string
  name: string
  description: string
  status: DashboardStatus
  page_count: number
  widget_count: number
  created_at: string
  updated_at: string
  last_refreshed_at: string | null
  /** The caller's role; absent on older responses. */
  my_role?: 'owner' | 'editor' | 'viewer' | null
}

export interface DashboardList {
  items: DashboardSummary[]
  total: number
  page: number
  page_size: number
}

export interface DashboardModel extends DashboardSummary {
  config_version: number
  last_generated_at: string | null
  generation_config: Record<string, unknown> | null
  pages: DashboardPageModel[]
  filters?: FilterDefinition[]
}

// ------------------------------------------------------------------ Phase 5: filters / drill ---
export type FilterType = 'select' | 'multi_select' | 'text' | 'date_range' | 'numeric_range'
export type FilterScope = 'dashboard' | 'page' | 'widget'
export type SelectionKind = 'values' | 'text' | 'date_range' | 'numeric_range'

/** A filter's value. `values` holds category values; null inside it means "records where it is empty". */
export interface FilterValue {
  values?: (string | null)[] | null
  text?: string | null
  start?: string | null
  end?: string | null
  min?: string | null
  max?: string | null
}

export interface FilterDefinition {
  id: string
  title: string
  scope: FilterScope
  page_id: string | null
  widget_id: string | null
  worksheet_id: string | null
  column_id: string
  filter_type: FilterType
  default_value: FilterValue | null
}

export interface FilterSelection {
  filter_id?: string | null
  origin: 'filter' | 'cross'
  scope: FilterScope
  page_id?: string | null
  widget_id?: string | null
  worksheet_id: string
  field: FieldRef
  kind: SelectionKind
  value: FilterValue
  source_widget_id?: string | null
}

export interface DrillState {
  widget_id: string
  values: (string | null)[]
}

export interface DrillInfo {
  levels: string[]
  level: number
  level_name: string
  values: (string | null)[]
  can_drill_down: boolean
  next_level: string | null
}

export interface AppliedFilterInfo {
  filter_id: string | null
  origin: 'filter' | 'cross'
  description: string
  applied: boolean
  reason: string | null
}

export interface FilterOption {
  value: string | null
  label: string
  count: number
}

export interface FilterOptions {
  kind: 'categories' | 'numeric_range' | 'date_range'
  column_name: string
  options: FilterOption[]
  total_distinct: number | null
  truncated: boolean
  min: string | null
  max: string | null
  message: string | null
}

export interface ValidationIssue {
  severity: 'error' | 'warning'
  code: string
  message: string
  widget_id: string | null
  page_id: string | null
  filter_id: string | null
}

export interface ValidationReport {
  dashboard_id: string
  valid: boolean
  status: DashboardStatus
  issues: ValidationIssue[]
}

export interface TableQuery {
  page: number
  sort: string | null
  dir: 'asc' | 'desc'
}

export interface VisualizationOption {
  visualization: Visualization
  recommended: boolean
  valid: boolean
  reason: string
  warnings: string[]
}

export interface RecommendationResponse {
  purpose: Purpose
  recommended: Visualization | null
  options: VisualizationOption[]
  dimension_type: string | null
  category_count: number | null
  default_date_grain: string | null
}

export interface ChartPlanItem {
  visualization: Visualization
  purpose?: Purpose | null
  title?: string | null
  dimension?: FieldRef | null
  measures: MeasureSpec[]
  date_grain?: string | null
  reason?: string | null
}

export interface GenerateRequest {
  project_id: string
  name: string
  description: string
  worksheet_id: string
  kpi_ids: string[]
  dimensions: FieldRef[]
  measures: MeasureSpec[]
  charts?: ChartPlanItem[] | null
  layout_preset: LayoutPreset
}

export interface DashboardPlan {
  name: string
  description: string
  worksheet_id: string
  layout_preset: LayoutPreset
  pages: {
    name: string
    description: string
    widgets: { body: WidgetBody; reason: string | null }[]
  }[]
  warnings: string[]
}

export type WidgetStatus = 'ok' | 'warning' | 'no_data' | 'undefined' | 'error' | 'unavailable'

export interface DashboardFilter {
  worksheet_id: string
  field: FieldRef
  value: string | null
  source_widget_id?: string | null
}

export interface KPIPayload {
  name: string | null
  calculation_type: string
  value: string | null
  display: string | null
  format_type: string
  status: string
  message: string | null
  comparison: Record<string, unknown> | null
}

export interface ChartPayload {
  dimension_id: string
  dimension_name: string
  dimension_type: string
  date_grain: string | null
  categories: (string | null)[]
  series: { name: string; values: (string | null)[]; displays: (string | null)[] }[]
  shown_categories: number
  total_categories: number
  truncated: boolean
  filterable: boolean
}

export interface ScatterPayload {
  dimension_name: string
  x_name: string
  y_name: string
  points: {
    label: string | null
    x: string | null
    y: string | null
    x_display: string | null
    y_display: string | null
  }[]
  shown_points: number
  total_points: number
  truncated: boolean
}

export interface TablePayload {
  mode: 'summary' | 'records'
  columns: { key: string; label: string; numeric: boolean }[]
  rows: (string | null)[][]
  page: number
  page_size: number
  total_rows: number
  sort: string | null
  sort_dir: 'asc' | 'desc'
  truncated: boolean
}

export interface CalculationDetail {
  label: string
  formula: string
  status: string
  counts: Counts | null
  warnings: Warning[]
  trace: Trace | null
}

export interface SourceInfo {
  worksheet_id: string | null
  worksheet_name: string | null
  data_source_filename: string | null
  available: boolean
  reason: string | null
}

export interface WidgetResult {
  widget_id: string
  title: string
  visualization_type: Visualization
  status: WidgetStatus
  message: string | null
  source: SourceInfo
  kpi: KPIPayload | null
  chart: ChartPayload | null
  scatter: ScatterPayload | null
  table: TablePayload | null
  calculations: CalculationDetail[]
  warnings: Warning[]
  dashboard_filter: { applied: boolean; description: string | null; reason: string | null } | null
  applied_filters?: AppliedFilterInfo[]
  drill?: DrillInfo | null
  calculated_at: string
}

export interface DashboardWarning {
  widget_id: string
  widget_title: string
  severity: 'warning' | 'error'
  code: string
  message: string
}

export interface DashboardResults {
  dashboard_id: string
  page_id: string | null
  widgets: WidgetResult[]
  warnings: DashboardWarning[]
  filter: DashboardFilter | null
  calculated_at: string
  refreshed_at: string | null
  summary: Record<string, number>
}

export type Purposes = Record<Purpose, string>
export const PURPOSE_LABELS: Record<Purpose, string> = {
  single_metric: 'Show one headline number',
  compare_categories: 'Compare categories',
  change_over_time: 'Show change over time',
  proportions: 'Show proportions of a whole',
  compare_measures: 'Compare two measures',
  detailed_records: 'List detailed records',
}
export const VIZ_LABELS: Record<Visualization, string> = {
  kpi: 'KPI card',
  bar: 'Bar chart',
  horizontal_bar: 'Horizontal bar chart',
  line: 'Line chart',
  area: 'Area chart',
  pie: 'Pie chart',
  donut: 'Donut chart',
  scatter: 'Scatter plot',
  table: 'Data table',
}
