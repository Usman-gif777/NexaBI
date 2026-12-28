import type { ContextInfo, GenerationStatus, UsageMeta } from '@/features/ai/dashboard-types'
import type { DocumentBody } from '@/features/dashboards/api'
import type { WidgetResult } from '@/features/dashboards/types'

export interface EditChange {
  index: number
  action: string
  description: string
  status: 'applied' | 'rejected'
  code: string | null
  reason: string | null
  widget_title: string | null
  destructive: boolean
}

export interface EditProposal {
  status: GenerationStatus
  message: string
  changes: EditChange[]
  document: DocumentBody | null
  changed_widget_ids: string[]
  preview: WidgetResult[]
  assumptions: string[]
  clarification_questions: string[]
  unsupported: string[]
  warnings: string[]
  context: ContextInfo | null
  usage: UsageMeta | null
  conversation_id: string | null
  message_id: string | null
}
