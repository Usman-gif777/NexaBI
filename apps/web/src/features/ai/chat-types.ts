/** Mirrors backend/app/ai/analytics_schemas.py. Every number in `answer` and `facts` comes from the BI engine. */
import type { ContextInfo, ProposedWidget, UsageMeta } from '@/features/ai/dashboard-types'

export interface AnswerRow {
  label: string | null
  is_empty: boolean
  value: string | null
  display: string | null
  records: number | null
}

export interface AnswerComparison {
  current_label: string
  current_display: string | null
  previous_label: string
  previous_display: string | null
  difference_display: string | null
  percentage_change_display: string | null
  period_source: string
}

export interface VerifiedAnswer {
  source: 'bi_engine'
  intent: string
  metric: string
  aggregation: string | null
  worksheet: string
  dimension: string | null
  filters: string[]
  period: string | null
  definition: string
  status: 'ok' | 'warning' | 'no_data' | 'undefined'
  value: string | null
  display: string | null
  rows: AnswerRow[]
  total_groups: number | null
  groups_truncated: boolean
  comparison: AnswerComparison | null
  records_total: number
  records_in_scope: number
  records_with_value: number
  records_excluded: number
  missing_note: string | null
  warnings: string[]
  formula: string
}

export interface Explanation {
  summary: string
  notes: string[]
  source: 'ai' | 'template'
}

export type ChatStatus = 'answered' | 'needs_clarification' | 'unsupported' | 'refused'

export interface ChatRequest {
  project_id: string
  question: string
  conversation_id?: string | null
  data_source_id?: string | null
  worksheet_ids?: string[]
  include_sensitive_column_names?: boolean
}

export interface ChatResult {
  status: ChatStatus
  message: string
  answer: VerifiedAnswer | null
  explanation: Explanation | null
  clarification_questions: string[]
  assumptions: string[]
  unsupported_reason: string | null
  suggested_questions: string[]
  context: ContextInfo | null
  usage: UsageMeta | null
  conversation_id: string | null
  message_id: string | null
}

export type InsightKind = 'summary' | 'trends' | 'comparison' | 'data_quality' | 'suggestions'

export interface InsightFact {
  id: string
  label: string
  value: string
  detail: string | null
}

export interface InsightText {
  text: string
  fact_ids: string[]
}

export interface InsightsResult {
  status: 'ok' | 'no_facts' | 'refused'
  kind: InsightKind
  worksheet: string
  headline: string
  facts: InsightFact[]
  findings: InsightText[]
  interpretations: InsightText[]
  recommendations: string[]
  data_quality: string[]
  suggested_questions: string[]
  suggested_widgets: ProposedWidget[]
  narrative_source: 'ai' | 'none'
  dropped_ai_items: number
  warnings: string[]
  usage: UsageMeta | null
  context: ContextInfo | null
  conversation_id: string | null
}

export interface ConversationSummary {
  id: string
  project_id: string
  dashboard_id: string | null
  kind: string
  title: string
  message_count: number
  created_at: string
  updated_at: string
}

export interface ConversationMessage {
  id: string
  seq: number
  role: 'user' | 'assistant'
  message_type: string
  content: string
  status: string
  created_at: string
}

export interface ConversationDetail extends ConversationSummary {
  messages: ConversationMessage[]
}
