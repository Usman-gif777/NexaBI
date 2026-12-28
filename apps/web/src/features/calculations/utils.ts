import type { CatalogField, FieldRef, Measure } from '@/features/calculations/types'

export const AGG_LABELS: Record<string, string> = {
  sum: 'Sum',
  avg: 'Average',
  median: 'Median',
  min: 'Min',
  max: 'Max',
  count_distinct: 'Count distinct',
  count_non_empty: 'Count non-empty',
  count: 'Count records',
}

export const OPERATOR_LABELS: Record<string, string> = {
  equals: 'equals',
  not_equals: 'does not equal',
  contains: 'contains',
  not_contains: 'does not contain',
  starts_with: 'starts with',
  ends_with: 'ends with',
  is_empty: 'is empty',
  is_not_empty: 'is not empty',
  gt: 'greater than',
  gte: 'greater than or equal',
  lt: 'less than',
  lte: 'less than or equal',
  between: 'between',
  before: 'before',
  after: 'after',
  is_true: 'is true',
  is_false: 'is false',
}

export const NO_VALUE_OPERATORS = new Set(['is_empty', 'is_not_empty', 'is_true', 'is_false'])

export interface FieldOption {
  ref: FieldRef
  name: string
  type: string
  aggregations: string[]
  operators: string[]
  usable: boolean
  isMeasure: boolean
}

const MEASURE_AGGS = ['sum', 'avg', 'median', 'min', 'max', 'count_non_empty', 'count_distinct']
const MEASURE_OPS = [
  'equals',
  'not_equals',
  'gt',
  'gte',
  'lt',
  'lte',
  'between',
  'is_empty',
  'is_not_empty',
]

export function toOptions(fields: CatalogField[], measures: Measure[]): FieldOption[] {
  return [
    ...fields.map((f) => ({
      ref: { kind: 'column', id: f.id } as FieldRef,
      name: f.name,
      type: f.data_type,
      aggregations: f.aggregations,
      operators: f.filter_operators,
      usable: f.usable,
      isMeasure: false,
    })),
    ...measures.map((m) => ({
      ref: { kind: 'measure', id: m.id } as FieldRef,
      name: m.name,
      type: 'measure',
      aggregations: MEASURE_AGGS,
      operators: MEASURE_OPS,
      usable: m.issues.length === 0,
      isMeasure: true,
    })),
  ]
}

export const refKey = (r: FieldRef) => `${r.kind}:${r.id}`
export const parseRefKey = (k: string): FieldRef | undefined => {
  const i = k.indexOf(':')
  return i < 0 ? undefined : { kind: k.slice(0, i) as FieldRef['kind'], id: k.slice(i + 1) }
}

export function describeError(e: unknown): string {
  return e instanceof Error ? e.message : 'Something went wrong.'
}
