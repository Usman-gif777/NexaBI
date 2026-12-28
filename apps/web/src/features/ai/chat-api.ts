import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { apiClient } from '@/lib/api-client'
import { aiKeys } from '@/features/ai/api'
import type {
  ChatRequest,
  ChatResult,
  ConversationDetail,
  ConversationSummary,
  InsightKind,
  InsightsResult,
} from '@/features/ai/chat-types'

const convKeys = {
  list: (projectId: string, kind: string) => ['ai', 'conversations', projectId, kind] as const,
  one: (id: string) => ['ai', 'conversation', id] as const,
}

/** One model call for the intent, one optional call for the wording. The BI engine produces every number. */
export function useAsk() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (body: ChatRequest) => apiClient.post<ChatResult>('/ai/chat', body),
    onSettled: () => qc.invalidateQueries({ queryKey: aiKeys.all }),
  })
}

export function useInsights() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (body: { project_id: string; worksheet_id: string; kind: InsightKind }) =>
      apiClient.post<InsightsResult>('/ai/insights', body),
    onSettled: () => qc.invalidateQueries({ queryKey: aiKeys.all }),
  })
}

export function useConversations(projectId: string, kind: string) {
  return useQuery({
    queryKey: convKeys.list(projectId, kind),
    enabled: Boolean(projectId),
    queryFn: () =>
      apiClient.get<{ items: ConversationSummary[] }>(
        `/ai/conversations?project_id=${projectId}&kind=${kind}&page_size=20`,
      ),
  })
}

/** Loaded on demand when the user opens a past conversation (not on render). */
export function useOpenConversation() {
  const qc = useQueryClient()
  return (id: string) =>
    qc.fetchQuery({
      queryKey: convKeys.one(id),
      staleTime: 0,
      queryFn: () => apiClient.get<ConversationDetail>(`/ai/conversations/${id}`),
    })
}

export function useDeleteConversation() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (id: string) => apiClient.delete<void>(`/ai/conversations/${id}`),
    onSuccess: () => qc.invalidateQueries({ queryKey: aiKeys.all }),
  })
}
