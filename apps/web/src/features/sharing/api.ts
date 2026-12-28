import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { apiClient } from '@/lib/api-client'
import type {
  AuditEntry,
  DashboardAccess,
  ShareCandidate,
  LinkCreated,
  ShareLink,
  ShareRole,
  Shares,
  ShareUser,
} from '@/features/sharing/types'

export const shareKeys = {
  access: (id: string) => ['dashboards', id, 'access'] as const,
  shares: (id: string) => ['dashboards', id, 'shares'] as const,
  audit: (id: string) => ['dashboards', id, 'shares', 'audit'] as const,
}

export function useDashboardAccess(id: string | undefined) {
  return useQuery({
    queryKey: shareKeys.access(id ?? ''),
    queryFn: () => apiClient.get<DashboardAccess>(`/dashboards/${id}/access`),
    enabled: Boolean(id),
    staleTime: 0,
    retry: false,
  })
}

export function useShares(id: string, enabled = true) {
  return useQuery({
    queryKey: shareKeys.shares(id),
    queryFn: () => apiClient.get<Shares>(`/dashboards/${id}/shares`),
    enabled,
    staleTime: 0,
  })
}

export function useShareAudit(id: string, enabled: boolean) {
  return useQuery({
    queryKey: shareKeys.audit(id),
    queryFn: () => apiClient.get<AuditEntry[]>(`/dashboards/${id}/shares/audit`),
    enabled,
    staleTime: 0,
  })
}

export const MIN_SEARCH = 3

/** Owner-only, prefix search scoped to one dashboard. The server limits and masks results. */
export function useShareCandidates(id: string, q: string) {
  const term = q.trim()
  return useQuery({
    queryKey: ['dashboards', id, 'share-candidates', term],
    queryFn: () =>
      apiClient.get<ShareCandidate[]>(
        `/dashboards/${id}/shares/candidates?q=${encodeURIComponent(term)}`,
      ),
    enabled: term.length >= MIN_SEARCH,
    staleTime: 10_000,
    retry: false,
  })
}

/** Mutations refresh the share list and the audit trail. */
function useShareMutation<V, R>(id: string, fn: (v: V) => Promise<R>) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: fn,
    onSettled: () => void qc.invalidateQueries({ queryKey: ['dashboards', id, 'shares'] }),
  })
}

export const useAddShare = (id: string) =>
  useShareMutation(id, (v: { user_id: string; role: ShareRole }) =>
    apiClient.post<ShareUser>(`/dashboards/${id}/shares/users`, v),
  )
export const useUpdateShare = (id: string) =>
  useShareMutation(id, (v: { user_id: string; role: ShareRole }) =>
    apiClient.put<ShareUser>(`/dashboards/${id}/shares/users/${v.user_id}`, { role: v.role }),
  )
export const useRemoveShare = (id: string) =>
  useShareMutation(id, (userId: string) =>
    apiClient.delete(`/dashboards/${id}/shares/users/${userId}`),
  )
export const useCreateLink = (id: string) =>
  useShareMutation(id, (v: { expires_in_days: number | null; password: string | null }) =>
    apiClient.post<LinkCreated>(`/dashboards/${id}/shares/links`, v),
  )
export const useUpdateLink = (id: string) =>
  useShareMutation(
    id,
    (v: {
      linkId: string
      body: {
        enabled?: boolean
        expires_in_days?: number
        clear_expiry?: boolean
        password?: string
        clear_password?: boolean
      }
    }) => apiClient.patch<ShareLink>(`/dashboards/${id}/shares/links/${v.linkId}`, v.body),
  )
export const useRegenerateLink = (id: string) =>
  useShareMutation(id, (linkId: string) =>
    apiClient.post<LinkCreated>(`/dashboards/${id}/shares/links/${linkId}/regenerate`, {}),
  )
export const useRevokeLink = (id: string) =>
  useShareMutation(id, (linkId: string) =>
    apiClient.delete(`/dashboards/${id}/shares/links/${linkId}`),
  )

/** The URL people open. The token lives in the path of the web app, never in a query string that gets logged. */
export function publicLinkUrl(token: string): string {
  return `${window.location.origin}/shared/${token}`
}
