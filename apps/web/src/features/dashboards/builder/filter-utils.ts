import type { FilterType, FilterValue } from '@/features/dashboards/types'

const NUMERIC = ['integer', 'decimal', 'currency', 'percentage']
const DATES = ['date', 'datetime']

/** Which filter controls fit a column type (mirrors the server's rule; the server re-validates). */
export function filterTypesFor(dataType: string): FilterType[] {
  if (dataType === 'text') return ['select', 'multi_select', 'text']
  if (dataType === 'boolean') return ['select', 'multi_select']
  if (NUMERIC.includes(dataType)) return ['select', 'multi_select', 'numeric_range']
  if (DATES.includes(dataType)) return ['date_range']
  return []
}

export const FILTER_TYPE_LABELS: Record<FilterType, string> = {
  select: 'Single select',
  multi_select: 'Multi-select',
  text: 'Text contains',
  date_range: 'Date range',
  numeric_range: 'Numeric range',
}

/** Short human summary of a filter's current value ("All" when nothing is selected). */
export function summarize(type: FilterType, v: FilterValue): string {
  if (type === 'select' || type === 'multi_select') {
    const vals = v.values ?? []
    if (vals.length === 0) return 'All'
    const shown = vals.map((x) => x ?? '(empty)')
    return shown.length <= 2
      ? shown.join(', ')
      : `${shown.slice(0, 2).join(', ')} +${shown.length - 2}`
  }
  if (type === 'text') return v.text?.trim() ? `contains “${v.text.trim()}”` : 'Any'
  const lo = type === 'date_range' ? v.start : v.min
  const hi = type === 'date_range' ? v.end : v.max
  if (lo && hi) return `${lo} – ${hi}`
  if (lo) return `from ${lo}`
  if (hi) return `up to ${hi}`
  return 'Any'
}

/** A numeric range is valid when both bounds (if given) are numbers and min <= max. */
export function rangeProblem(type: FilterType, v: FilterValue): string | null {
  if (type === 'numeric_range') {
    const lo = v.min ? Number(v.min) : null
    const hi = v.max ? Number(v.max) : null
    if ((lo !== null && Number.isNaN(lo)) || (hi !== null && Number.isNaN(hi)))
      return 'Enter numbers only.'
    if (lo !== null && hi !== null && lo > hi) return 'The minimum is greater than the maximum.'
  }
  if (type === 'date_range' && v.start && v.end && v.start > v.end)
    return 'The start date is after the end date.'
  return null
}
