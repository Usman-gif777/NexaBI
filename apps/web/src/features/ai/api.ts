import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { apiClient } from '@/lib/api-client'
import type { AIHistoryPage, AIStatus, AIUsage, ConnectionTestResult } from '@/features/ai/types'

export const aiKeys = {
  all: ['ai'] as const,
  status: ['ai', 'status'] as const,
  usage: ['ai', 'usage'] as const,
  history: (page: number, status: string) => ['ai', 'history', page, status] as const,
}

/** All an ordinary user may know about AI: can it be used right now? (Details are administrator-only.) */
export function useAIAvailability() {
  return useQuery({
    queryKey: ['ai', 'availability'] as const,
    queryFn: () => apiClient.get<{ available: boolean }>('/ai/availability'),
    retry: false,
  })
}

/** Administrators only: the full configuration. Pass enabled=false for everyone else (the server refuses with 403). */
export function useAIStatus(enabled = true) {
  return useQuery({
    queryKey: aiKeys.status,
    queryFn: () => apiClient.get<AIStatus>('/ai/status'),
    enabled,
    retry: false,
  })
}

export function useAIUsage() {
  return useQuery({
    queryKey: aiKeys.usage,
    queryFn: () => apiClient.get<AIUsage>('/ai/usage?period=month'),
    retry: false,
  })
}

export function useAIHistory(page: number, status: '' | 'error') {
  const qs = new URLSearchParams({ page: String(page), page_size: '8' })
  if (status) qs.set('status', status)
  return useQuery({
    queryKey: aiKeys.history(page, status),
    queryFn: () => apiClient.get<AIHistoryPage>(`/ai/usage/history?${qs}`),
    placeholderData: keepPreviousData,
    retry: false,
  })
}

/** Explicit, user-initiated only: nothing in the UI calls this automatically. */
export function useTestConnection() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: () => apiClient.post<ConnectionTestResult>('/ai/test-connection', {}),
    onSettled: () => qc.invalidateQueries({ queryKey: aiKeys.all }),
  })
}
