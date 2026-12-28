/** Mirrors backend/app/ai/dashboard_schemas.py. The draft carries real ids the server resolved. */
import type { Layout, WidgetBody, WidgetResult, Visualization } from '@/features/dashboards/types'

export interface ProposedWidget {
  id: string
  visualization_type: Visualization
  title: string
  worksheet_id: string
  body: WidgetBody | null
  new_kpi: { name: string; description?: string; format_type?: string } | null
  summary: string
  notes: string[]
  layout: Layout | null
}

export interface ProposedPage {
  id: string
  name: string
  description: string
  widgets: ProposedWidget[]
}

export interface DashboardDraft {
  project_id: string
  data_source_id: string | null
  title: string
  description: string
  pages: ProposedPage[]
  filters: Record<string, unknown>[]
}

export interface AIIssue {
  severity: 'error' | 'warning'
  code: string
  message: string
  page_index: number | null
  widget_index: number | null
  widget_title: string | null
}

export interface ContextInfo {
  worksheets_sent: number
  columns_sent: number
  column_names_withheld: number
  token_estimate: number
  truncated: boolean
  warnings: string[]
}

export interface UsageMeta {
  model: string
  prompt_tokens: number | null
  completion_tokens: number | null
  estimated_cost_usd: string | null
  duration_ms: number
  attempts: number
  cost_is_estimate: boolean
}

export type GenerationStatus =
  'ready' | 'partial' | 'needs_clarification' | 'unsupported' | 'refused'

export interface GenerateRequest {
  project_id: string
  data_source_id?: string | null
  worksheet_ids?: string[]
  request: string
  conversation_id?: string | null
  include_sensitive_column_names?: boolean
}

export interface GenerationResult {
  status: GenerationStatus
  message: string
  draft: DashboardDraft | null
  clarification_questions: string[]
  assumptions: string[]
  warnings: string[]
  unsupported: string[]
  issues: AIIssue[]
  context: ContextInfo | null
  usage: UsageMeta | null
  preview: WidgetResult[]
  conversation_id: string | null
  message_id: string | null
}

export interface ApplyResult {
  dashboard_id: string
  name: string
  status: 'draft'
  page_count: number
  widget_count: number
  created_kpis: string[]
  dropped_widgets: string[]
  warnings: string[]
}
