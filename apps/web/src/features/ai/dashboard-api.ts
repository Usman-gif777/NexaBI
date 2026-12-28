import { useMutation, useQueryClient } from '@tanstack/react-query'
import { apiClient } from '@/lib/api-client'
import { aiKeys } from '@/features/ai/api'
import type {
  ApplyResult,
  DashboardDraft,
  GenerateRequest,
  GenerationResult,
} from '@/features/ai/dashboard-types'

/** One model call per generate. Nothing else on this page (preview, validate, apply) spends AI budget. */
export function useGenerateDashboard() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (body: GenerateRequest) =>
      apiClient.post<GenerationResult>('/ai/dashboard/generate', body),
    onSettled: () => qc.invalidateQueries({ queryKey: aiKeys.all }),
  })
}

export function useApplyDraft() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (body: {
      draft: DashboardDraft
      drop_invalid_widgets?: boolean
      conversation_id?: string | null
    }) => apiClient.post<ApplyResult>('/ai/dashboard/apply', body),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ['dashboards'] })
      void qc.invalidateQueries({ queryKey: ['calc'] })
    },
  })
}
