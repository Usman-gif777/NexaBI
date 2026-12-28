export type DataSourceFileType = 'xlsx' | 'xls' | 'csv'

export type DataSourceStatus =
  'uploaded' | 'pending' | 'processing' | 'processed' | 'partially_processed' | 'failed'

export interface DataSource {
  id: string
  project_id: string
  project_name: string
  original_filename: string
  file_extension: DataSourceFileType
  mime_type: string
  file_size: number
  status: DataSourceStatus
  worksheet_count: number
  processing_started_at: string | null
  processing_completed_at: string | null
  processing_error: string | null
  created_at: string
  updated_at: string
}
