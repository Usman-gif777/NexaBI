import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { apiClient } from '@/lib/api-client'
import { API_BASE_URL } from '@/lib/config'
import { uploadFile } from '@/lib/upload'
import { dataSourceKeys } from '@/features/data-sources/keys'
import type { DataSource } from '@/features/data-sources/types'
import { projectKeys } from '@/features/projects/api'

export function useDataSources(projectId?: string) {
  return useQuery({
    queryKey: dataSourceKeys.list(projectId),
    queryFn: () =>
      apiClient.get<DataSource[]>(
        projectId ? `/data-sources?project_id=${encodeURIComponent(projectId)}` : '/data-sources',
      ),
  })
}

export function useDataSource(id: string | undefined) {
  return useQuery({
    queryKey: dataSourceKeys.detail(id ?? ''),
    queryFn: () => apiClient.get<DataSource>(`/data-sources/${id}`),
    enabled: Boolean(id),
    staleTime: 0,
  })
}

/** Link target for the browser to download the original file. Only the validated ID is used. */
export function dataSourceDownloadUrl(id: string): string {
  return `${API_BASE_URL}/data-sources/${encodeURIComponent(id)}/download`
}

export function useUploadDataSource() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: ({
      projectId,
      file,
      onProgress,
    }: {
      projectId: string
      file: File
      onProgress?: (fraction: number) => void
    }) =>
      uploadFile<DataSource>(
        `/projects/${encodeURIComponent(projectId)}/data-sources`,
        file,
        onProgress,
      ),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: dataSourceKeys.all })
      await queryClient.invalidateQueries({ queryKey: projectKeys.all })
    },
  })
}

export function useDeleteDataSource() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (id: string) => apiClient.delete(`/data-sources/${id}`),
    onSuccess: async (_data, id) => {
      queryClient.removeQueries({ queryKey: dataSourceKeys.detail(id) })
      await queryClient.invalidateQueries({ queryKey: dataSourceKeys.all })
      await queryClient.invalidateQueries({ queryKey: projectKeys.all })
    },
  })
}
