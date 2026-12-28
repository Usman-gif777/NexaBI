import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { apiClient } from '@/lib/api-client'
import { dataSourceKeys } from '@/features/data-sources/keys'
import type { Project, ProjectFormValues } from '@/features/projects/types'

export const projectKeys = {
  all: ['projects'] as const,
  detail: (id: string) => ['projects', id] as const,
}

export function useProjects() {
  return useQuery({
    queryKey: projectKeys.all,
    queryFn: () => apiClient.get<Project[]>('/projects'),
  })
}

export function useProject(id: string | undefined) {
  return useQuery({
    queryKey: projectKeys.detail(id ?? ''),
    queryFn: () => apiClient.get<Project>(`/projects/${id}`),
    enabled: Boolean(id),
    staleTime: 0, // always revalidate on mount so a deleted project never shows from cache
  })
}

export function useCreateProject() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (values: ProjectFormValues) =>
      apiClient.post<Project>('/projects', {
        ...values,
        organization_id: values.organization_id || undefined,
      }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: projectKeys.all }),
  })
}

export function useUpdateProject() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: ({ id, values }: { id: string; values: ProjectFormValues }) =>
      apiClient.put<Project>(`/projects/${id}`, {
        name: values.name,
        description: values.description,
        status: values.status,
      }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: projectKeys.all }),
  })
}

export function useDeleteProject() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (id: string) => apiClient.delete(`/projects/${id}`),
    // Invalidate only the list: invalidating the ['projects', id] prefix would refetch the
    // just-deleted detail query (404) while its page is still mounted.
    onSuccess: async (_data, id) => {
      // Refresh every data-source list EXCEPT the deleted project's own: it is still mounted on
      // the detail page and refetching it would 404. Mark it stale without refetching instead.
      const own = dataSourceKeys.list(id)
      await queryClient.invalidateQueries({
        queryKey: dataSourceKeys.all,
        predicate: (q) => q.queryKey[1] !== 'list' || q.queryKey[2] !== own[2],
      })
      await queryClient.invalidateQueries({ queryKey: own, refetchType: 'none' })
      await queryClient.invalidateQueries({ queryKey: projectKeys.all, exact: true })
    },
  })
}
