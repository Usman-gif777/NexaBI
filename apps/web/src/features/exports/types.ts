export type ExportFormat = 'pdf' | 'png' | 'pptx' | 'xlsx' | 'csv'
export type ExportScope = 'dashboard' | 'pages' | 'widget'
export type ReportLayout = 'executive' | 'standard' | 'compact'
export type Orientation = 'landscape' | 'portrait'
export type Paper = 'a4' | 'letter'
export type ExportTheme = 'light' | 'dark'

export interface ExportRequest {
  format: ExportFormat
  scope: ExportScope
  page_ids?: string[]
  widget_id?: string
  expected_version: number
  theme: ExportTheme
  layout: ReportLayout
  orientation: Orientation
  paper: Paper
  scale: 1 | 2 | 3
  include_title_slide?: boolean
  include_summary_slide?: boolean
  csv_data?: 'displayed' | 'underlying'
}

export interface ExportRecord {
  id: string
  dashboard_id: string
  format: ExportFormat
  status: 'completed' | 'failed'
  filename: string | null
  size_bytes: number | null
  content_type: string | null
  dashboard_version: number
  scope_label: string
  error_code: string | null
  error_message: string | null
  created_at: string
  expires_at: string
  duration_ms: number | null
  download_url: string | null
}
