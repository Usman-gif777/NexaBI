import type { CellValue } from '@/features/worksheets/types'

export const TYPE_LABELS: Record<string, string> = {
  text: 'Text',
  integer: 'Integer',
  decimal: 'Decimal',
  currency: 'Currency',
  percentage: 'Percentage',
  boolean: 'Boolean',
  date: 'Date',
  datetime: 'Date & time',
  time: 'Time',
  mixed: 'Mixed',
  empty: 'Empty',
}

export function typeLabel(type: string): string {
  return TYPE_LABELS[type] ?? type
}

export function formatCell(value: CellValue, type: string): string {
  if (value === null) return ''
  if (typeof value === 'boolean') return value ? 'TRUE' : 'FALSE'
  if (type === 'date' && typeof value === 'string') return value.slice(0, 10)
  return String(value)
}

export function formatNumber(value: number | null | undefined, digits = 2): string {
  if (value === null || value === undefined) return '—'
  return value.toLocaleString(undefined, { maximumFractionDigits: digits })
}

export function formatPct(value: number | null | undefined): string {
  return value === null || value === undefined ? '—' : `${formatNumber(value, 1)}%`
}
