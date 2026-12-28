import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { apiClient } from '@/lib/api-client'

export interface AdminUser {
  id: string
  email: string
  display_name: string
  is_admin: boolean
  is_active: boolean
  last_login_at: string | null
  mfa_enabled?: boolean
}
export interface AuditRow {
  id: string
  created_at: string
  actor_name: string | null
  action: string
  target_kind: string | null
  target_id: string | null
  outcome: 'success' | 'denied' | 'failed'
  status_code: number | null
}
export interface SystemOverview {
  app: { name: string; version: string; environment: string }
  database: {
    ok: boolean
    dialect?: string
    revision?: string
    latency_ms?: number
    error?: string
  }
  storage: { ok: boolean; error?: string }
  backup: { configured: boolean; last_backup_at: string | null; stale: boolean; note?: string }
  accounts: { total: number; admins: number; active_sessions: number }
  exports_last_24h: Record<string, number>
  ai: { enabled: boolean; requests_this_month: number }
  http: {
    requests: number
    server_error_rate: number
    mean_latency_ms: number
    uptime_seconds: number
  }
  security: { registration: string; cookie_secure: boolean; trusted_proxy_hops: number }
}

export const adminKeys = {
  users: ['admin', 'users'] as const,
  audit: (f: string) => ['admin', 'audit', f] as const,
  system: ['admin', 'system'] as const,
}

export const useAdminUsers = () =>
  useQuery({ queryKey: adminKeys.users, queryFn: () => apiClient.get<AdminUser[]>('/admin/users') })

export const useAudit = (outcome: string, action: string) => {
  const qs = new URLSearchParams({ limit: '100' })
  if (outcome) qs.set('outcome', outcome)
  if (action.trim()) qs.set('action', action.trim())
  return useQuery({
    queryKey: adminKeys.audit(qs.toString()),
    queryFn: () => apiClient.get<AuditRow[]>(`/admin/audit?${qs}`),
  })
}

export const useSystem = () =>
  useQuery({
    queryKey: adminKeys.system,
    queryFn: () => apiClient.get<SystemOverview>('/admin/system'),
    refetchInterval: 30_000,
  })

export function useUpdateUser() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (v: { id: string; body: { is_active?: boolean; is_admin?: boolean } }) =>
      apiClient.patch<AdminUser>(`/admin/users/${v.id}`, v.body),
    onSettled: () => void qc.invalidateQueries({ queryKey: ['admin'] }),
  })
}

export const useResetPassword = () =>
  useMutation({
    mutationFn: (v: { id: string; new_password: string }) =>
      apiClient.post<void>(`/admin/users/${v.id}/reset-password`, { new_password: v.new_password }),
  })

export const useChangePassword = () =>
  useMutation({
    mutationFn: (v: { current_password: string; new_password: string }) =>
      apiClient.post<void>('/auth/password', v),
  })

export const useResetMfa = () => {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (id: string) => apiClient.post<void>(`/admin/users/${id}/reset-mfa`, {}),
    onSettled: () => void qc.invalidateQueries({ queryKey: ['admin'] }),
  })
}
