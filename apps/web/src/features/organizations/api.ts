import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { apiClient } from '@/lib/api-client'

export type OrgRole = 'admin' | 'member'
export interface Organization {
  id: string
  name: string
  role: OrgRole | null
  members: number | null
  projects: number | null
}
export interface OrgMember {
  user_id: string
  display_name: string
  email: string
  role: OrgRole
}

export const orgKeys = {
  mine: ['organizations', 'mine'] as const,
  all: ['organizations', 'all'] as const,
  members: (id: string) => ['organizations', 'members', id] as const,
}

export const useMyOrganizations = (enabled = true) =>
  useQuery({
    enabled,
    queryKey: orgKeys.mine,
    queryFn: () => apiClient.get<Organization[]>('/organizations'),
  })

export const useAllOrganizations = () =>
  useQuery({
    queryKey: orgKeys.all,
    queryFn: () => apiClient.get<Organization[]>('/admin/organizations'),
  })

export const useOrgMembers = (id: string | null) =>
  useQuery({
    queryKey: orgKeys.members(id ?? ''),
    queryFn: () => apiClient.get<OrgMember[]>(`/organizations/${id}/members`),
    enabled: Boolean(id),
  })

function useInvalidating<V, R>(fn: (v: V) => Promise<R>) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: fn,
    onSettled: () => void qc.invalidateQueries({ queryKey: ['organizations'] }),
  })
}

export const useCreateOrganization = () =>
  useInvalidating((v: { name: string; first_admin_user_id?: string }) =>
    apiClient.post<Organization>('/admin/organizations', v),
  )

export const useAddMember = () =>
  useInvalidating((v: { org: string; user_id: string; role: OrgRole }) =>
    apiClient.post<OrgMember>(`/organizations/${v.org}/members`, {
      user_id: v.user_id,
      role: v.role,
    }),
  )

export const useSetMemberRole = () =>
  useInvalidating((v: { org: string; user_id: string; role: OrgRole }) =>
    apiClient.put<void>(`/organizations/${v.org}/members/${v.user_id}`, { role: v.role }),
  )

export const useRemoveMember = () =>
  useInvalidating((v: { org: string; user_id: string }) =>
    apiClient.delete(`/organizations/${v.org}/members/${v.user_id}`),
  )

export const useMoveProject = () => {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (v: { project: string; organization_id: string | null }) =>
      apiClient.put<{ organization_id: string | null; shares_removed: number }>(
        `/projects/${v.project}/organization`,
        { organization_id: v.organization_id },
      ),
    onSettled: () => {
      void qc.invalidateQueries({ queryKey: ['projects'] })
      void qc.invalidateQueries({ queryKey: ['organizations'] })
    },
  })
}
