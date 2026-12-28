export type Role = 'dimension' | 'measure' | 'restricted' | 'unusable'
export type FormatType = 'number' | 'currency' | 'percentage'
export type Grain = 'year' | 'quarter' | 'month' | 'week' | 'day' | 'month_name' | 'year_month'
export type ResultStatus = 'ok' | 'warning' | 'no_data' | 'undefined'

export interface FieldRef {
  kind: 'column' | 'measure'
  id: string
}

export interface CatalogField {
  id: string
  name: string
  column_reference: string
  data_type: string
  suggested_role: Role
  suggestion_reasons: string[]
  role: Role
  role_source: 'suggested' | 'user'
  allowed_roles: string[]
  usable: boolean
  notes: string[]
  missing_count: number
  distinct_count: number
  value_unit: string | null
  filter_operators: string[]
  aggregations: string[]
}

export interface Measure {
  id: string
  worksheet_id: string
  name: string
  description: string | null
  expression: string
  format_type: FormatType
  issues: string[]
}

export interface FieldCatalog {
  worksheet_id: string
  worksheet_name: string
  data_source_filename: string
  status: string
  is_truncated: boolean
  total_rows: number
  warnings: string[]
  fields: CatalogField[]
  measures: Measure[]
}

export interface Warning {
  code: string
  message: string
}

export interface Counts {
  total_records: number
  records_in_scope: number
  filtered_out: number
  records_with_value: number
  records_excluded: number
}

export interface Trace {
  engine_version: string
  calculated_at: string
  worksheet_name: string
  data_source_filename: string | null
  formula: string
  source_fields: { id: string; name: string; type: string }[]
  filters: { count: number; description: string | null }
  rounding: string
}

export interface GroupRow {
  key: string | null
  is_empty: boolean
  value: string | null
  display: string | null
  records: number
  records_with_value: number
  records_excluded: number
}

export interface AggregationResult {
  operation: string
  value: string | null
  display: string | null
  status: ResultStatus
  counts: Counts
  groups: GroupRow[] | null
  total_groups: number | null
  groups_truncated: boolean
  warnings: Warning[]
  trace: Trace
}

export interface PeriodValue {
  label: string
  start: string
  end: string
  value: string | null
  display: string | null
  records: number
}

export interface PeriodComparison {
  grain: string
  comparison: string
  current: PeriodValue
  previous: PeriodValue
  difference: string | null
  percentage_change: string | null
  status: ResultStatus
  message: string | null
  warnings: Warning[]
}

export interface KPIResult {
  name: string | null
  calculation_type: string
  value: string | null
  display: string | null
  status: ResultStatus
  message: string | null
  numerator: string | null
  denominator: string | null
  formula: string
  counts: Counts
  comparison: PeriodComparison | null
  warnings: Warning[]
  trace: Trace
}

export interface MeasurePreview {
  validation: { valid: boolean; errors: string[] }
  sample_rows: {
    row_number: number
    inputs: Record<string, string | null>
    result: string | null
    note: string | null
  }[]
  rows_evaluated: number
  rows_with_result: number
  rows_null_result: number
  rows_division_by_zero: number
  warnings: Warning[]
}

export interface Validation {
  valid: boolean
  errors: string[]
}

export interface AggSpec {
  field?: FieldRef
  aggregation: string
}

export interface FilterCondition {
  field: FieldRef
  operator: string
  value?: string | number | boolean | null
  value_to?: string | number | boolean | null
}

export interface FilterGroup {
  logic: 'and' | 'or'
  conditions: FilterCondition[]
}

export interface AggregateRequest {
  field?: FieldRef
  aggregation: string
  filters?: FilterGroup
  group_by?: { field: FieldRef; date_grain?: Grain }
}

export type KPIConfig =
  | { type: 'aggregation'; value: AggSpec; filters?: FilterGroup }
  | {
      type: 'ratio'
      numerator: AggSpec
      denominator: AggSpec
      multiplier: number
      filters?: FilterGroup
    }
  | {
      type: 'comparison'
      value: AggSpec
      date_field: FieldRef
      grain: 'year' | 'quarter' | 'month' | 'week' | 'day'
      comparison: 'previous_period' | 'year_over_year'
      period?: string | null
      metric: 'current' | 'previous' | 'difference' | 'percentage_change' | 'growth_rate'
      filters?: FilterGroup
    }

export interface KPI {
  id: string
  name: string
  description: string | null
  calculation_type: string
  configuration: KPIConfig
  format_type: FormatType
  issues: string[]
}

export interface KPITemplate {
  id: string
  name: string
  category: 'basic' | 'ratio' | 'comparison'
  description: string
  calculation_type: 'aggregation' | 'ratio' | 'comparison'
  format_type: FormatType
  multiplier: number | null
  slots: { slot: string; label: string; accepts: string; default_aggregation: string | null }[]
  notes: string
}

export interface Page<T> {
  items: T[]
  total: number
  page: number
  page_size: number
}

export type AnyResult =
  | { kind: 'aggregation'; label: string; data: AggregationResult }
  | { kind: 'kpi'; label: string; data: KPIResult }
  | { kind: 'comparison'; label: string; data: PeriodComparison & { trace: Trace; counts: Counts } }
