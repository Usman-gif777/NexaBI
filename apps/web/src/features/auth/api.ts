import { useMutation, useQuery, useQueryClient, type QueryClient } from '@tanstack/react-query'
import { ApiError, apiClient } from '@/lib/api-client'
import type { Session, User } from '@/features/auth/types'

export const authKeys = { me: ['auth', 'me'] as const }

/** Drop every cached resource except the session itself, so nothing of the previous user can be shown. */
function dropUserData(qc: QueryClient) {
  qc.removeQueries({ predicate: (q) => q.queryKey[0] !== 'auth' })
}

/** The signed-in user, or null when there is no valid session (never throws for a 401). */
export function useMe() {
  return useQuery({
    queryKey: authKeys.me,
    queryFn: async (): Promise<User | null> => {
      try {
        return await apiClient.get<User>('/auth/me')
      } catch (e) {
        if (e instanceof ApiError && e.status === 401) return null
        throw e
      }
    },
    staleTime: 60_000,
    retry: false,
  })
}

export function useLogin() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (v: { email: string; password: string; mfa_code?: string }) =>
      apiClient.post<Session>('/auth/login', v),
    onSuccess: (s) => {
      dropUserData(qc)
      qc.setQueryData(authKeys.me, s.user)
    },
  })
}

export interface AuthConfig {
  registration: 'open' | 'setup' | 'closed'
  setup_code_required: boolean
  first_account: boolean
  password_reset_available?: boolean
  sso_enabled?: boolean
  sso_label?: string | null
}

/** What the server allows before sign-in (public, no secrets). */
export function useAuthConfig() {
  return useQuery({
    queryKey: ['auth', 'config'] as const,
    queryFn: () => apiClient.get<AuthConfig>('/auth/config'),
    staleTime: 30_000,
    retry: false,
  })
}

export function useRegister() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (v: {
      email: string
      display_name: string
      password: string
      setup_code?: string
    }) => apiClient.post<Session>('/auth/register', v),
    onSuccess: (s) => {
      dropUserData(qc)
      qc.setQueryData(authKeys.me, s.user)
    },
  })
}

export function useLogout() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: () => apiClient.post<void>('/auth/logout', {}),
    onSettled: () => {
      dropUserData(qc)
      qc.setQueryData(authKeys.me, null)
    },
  })
}

export interface MfaSetup {
  secret: string
  otpauth_uri: string
}

const refreshMe = (qc: QueryClient) => void qc.invalidateQueries({ queryKey: authKeys.me })

export function useMfaSetup() {
  return useMutation({ mutationFn: () => apiClient.post<MfaSetup>('/auth/mfa/setup', {}) })
}

export function useMfaEnable() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (code: string) =>
      apiClient.post<{ recovery_codes: string[] }>('/auth/mfa/enable', { code }),
    onSuccess: () => refreshMe(qc),
  })
}

export function useMfaDisable() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (v: { password: string; code: string }) =>
      apiClient.post<void>('/auth/mfa/disable', v),
    onSuccess: () => refreshMe(qc),
  })
}

export const usePasswordResetRequest = () =>
  useMutation({
    mutationFn: (email: string) =>
      apiClient.post<{ status: string }>('/auth/password-reset/request', { email }),
  })

export const usePasswordResetConfirm = () =>
  useMutation({
    mutationFn: (v: { token: string; new_password: string }) =>
      apiClient.post<void>('/auth/password-reset/confirm', v),
  })
