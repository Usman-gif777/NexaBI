import { useMutation, useQueryClient } from '@tanstack/react-query'
import { apiClient } from '@/lib/api-client'
import { aiKeys } from '@/features/ai/api'
import type { EditProposal } from '@/features/ai/edit-types'
import type { DocumentBody } from '@/features/dashboards/api'

/** One model call. The server only proposes; nothing is saved until the editor's own Save. */
export function useProposeEdit(dashboardId: string) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (body: {
      instruction: string
      document: DocumentBody
      conversation_id?: string | null
    }) =>
      apiClient.post<EditProposal>('/ai/dashboard/edit', { dashboard_id: dashboardId, ...body }),
    onSettled: () => qc.invalidateQueries({ queryKey: aiKeys.all }),
  })
}
