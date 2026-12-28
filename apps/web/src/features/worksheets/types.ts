import type { DataSource } from '@/features/data-sources/types'

export type WorksheetStatus = 'pending' | 'processed' | 'empty' | 'failed'

export interface Worksheet {
  id: string
  data_source_id: string
  name: string
  position: number
  is_hidden: boolean
  is_selected: boolean
  status: WorksheetStatus
  error_message: string | null
  detected_header_row: number | null
  header_row: number | null
  header_source: 'detected' | 'manual'
  header_confidence: number | null
  needs_header_confirmation: boolean
  total_rows: number
  total_columns: number
  is_truncated: boolean
  updated_at: string
}

export interface ProcessResponse {
  data_source: DataSource
  worksheets: Worksheet[]
}

export interface HeaderCandidate {
  row: number
  score: number
  preview: string[]
  reasons: string[]
}

export interface HeaderDetection {
  worksheet_id: string
  detected_header_row: number | null
  header_row: number | null
  source: 'detected' | 'manual'
  confidence: number | null
  needs_confirmation: boolean
  candidates: HeaderCandidate[]
}

export interface WorksheetColumn {
  id: string
  position: number
  column_reference: string
  original_name: string | null
  display_name: string
  is_blank_header: boolean
  is_duplicate_header: boolean
  inferred_type: string
  physical_type: string
  semantic_type: string | null
  type_confidence: number | null
}

export type CellValue = string | number | boolean | null

export interface PreviewResponse {
  worksheet_id: string
  columns: WorksheetColumn[]
  rows: { row_number: number; values: CellValue[] }[]
  page: number
  page_size: number
  total_rows: number
  total_pages: number
  search: string | null
  is_truncated: boolean
}

export interface ColumnProfile {
  column_id: string
  display_name: string
  inferred_type: string
  non_empty_count: number
  empty_count: number
  null_pct: number | null
  distinct_count: number
  unique_pct: number | null
  duplicate_values: number
  min_value: number | null
  max_value: number | null
  mean_value: number | null
  median_value: number | null
  sum_value: number | null
  earliest: string | null
  latest: string | null
  sample_values: CellValue[]
  additional_statistics: Record<string, unknown>
}

export interface QualityIndicator {
  code: string
  severity: 'info' | 'warning'
  message: string
  count: number | null
  columns: string[]
}

export interface WorksheetProfile {
  worksheet_id: string
  total_rows: number
  total_columns: number
  empty_rows: number
  empty_columns: number
  non_empty_cells: number
  missing_cells: number
  duplicate_rows: number
  completeness_pct: number | null
  formula_cells: number
  uncached_formula_cells: number
  error_cells: number
  is_truncated: boolean
  quality_indicators: QualityIndicator[]
  columns: ColumnProfile[]
  profiled_at: string
  profile_version: number
}
