import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { apiClient } from '@/lib/api-client'
import { dataSourceKeys } from '@/features/data-sources/keys'
import type {
  ColumnProfile,
  HeaderDetection,
  PreviewResponse,
  ProcessResponse,
  Worksheet,
  WorksheetColumn,
  WorksheetProfile,
} from '@/features/worksheets/types'

export const worksheetKeys = {
  all: ['worksheets'] as const,
  list: (dataSourceId: string) => ['worksheets', 'list', dataSourceId] as const,
  detail: (id: string) => ['worksheets', 'detail', id] as const,
  // Everything derived from one worksheet shares this prefix so it can be invalidated together.
  derived: (id: string) => ['worksheets', 'derived', id] as const,
  preview: (id: string, page: number, size: number, search: string) =>
    ['worksheets', 'derived', id, 'preview', page, size, search] as const,
  columns: (id: string) => ['worksheets', 'derived', id, 'columns'] as const,
  profile: (id: string) => ['worksheets', 'derived', id, 'profile'] as const,
  header: (id: string) => ['worksheets', 'derived', id, 'header'] as const,
  column: (id: string, columnId: string) =>
    ['worksheets', 'derived', id, 'column', columnId] as const,
}

export function useWorksheets(dataSourceId: string | undefined, enabled = true) {
  return useQuery({
    queryKey: worksheetKeys.list(dataSourceId ?? ''),
    queryFn: () => apiClient.get<Worksheet[]>(`/data-sources/${dataSourceId}/worksheets`),
    enabled: Boolean(dataSourceId) && enabled,
    staleTime: 0,
  })
}

export function useProcessDataSource() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (id: string) => apiClient.post<ProcessResponse>(`/data-sources/${id}/process`, {}),
    onSuccess: async (result, id) => {
      queryClient.setQueryData(dataSourceKeys.detail(id), result.data_source)
      queryClient.setQueryData(worksheetKeys.list(id), result.worksheets)
      queryClient.removeQueries({ queryKey: ['worksheets', 'derived'] })
      await queryClient.invalidateQueries({ queryKey: ['data-sources', 'list'] })
    },
  })
}

export function useWorksheetPreview(
  id: string | undefined,
  page: number,
  size: number,
  search: string,
) {
  return useQuery({
    queryKey: worksheetKeys.preview(id ?? '', page, size, search),
    queryFn: () => {
      const q = new URLSearchParams({ page: String(page), page_size: String(size) })
      if (search) q.set('search', search)
      return apiClient.get<PreviewResponse>(`/worksheets/${id}/preview?${q.toString()}`)
    },
    enabled: Boolean(id),
    placeholderData: keepPreviousData,
  })
}

export function useWorksheetColumns(id: string | undefined) {
  return useQuery({
    queryKey: worksheetKeys.columns(id ?? ''),
    queryFn: () => apiClient.get<WorksheetColumn[]>(`/worksheets/${id}/columns`),
    enabled: Boolean(id),
  })
}

export function useWorksheetProfile(id: string | undefined) {
  return useQuery({
    queryKey: worksheetKeys.profile(id ?? ''),
    queryFn: () => apiClient.get<WorksheetProfile>(`/worksheets/${id}/profile`),
    enabled: Boolean(id),
  })
}

export function useHeaderDetection(id: string | undefined) {
  return useQuery({
    queryKey: worksheetKeys.header(id ?? ''),
    queryFn: () => apiClient.get<HeaderDetection>(`/worksheets/${id}/header-detection`),
    enabled: Boolean(id),
  })
}

export function useColumnProfile(worksheetId: string | undefined, columnId: string | null) {
  return useQuery({
    queryKey: worksheetKeys.column(worksheetId ?? '', columnId ?? ''),
    queryFn: () =>
      apiClient.get<ColumnProfile>(`/worksheets/${worksheetId}/columns/${columnId}/profile`),
    enabled: Boolean(worksheetId && columnId),
  })
}

function useWorksheetMutation<V>(fn: (v: V) => Promise<Worksheet>, getId: (v: V) => string) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: fn,
    onSuccess: async (ws, v) => {
      await queryClient.invalidateQueries({ queryKey: worksheetKeys.derived(getId(v)) })
      await queryClient.invalidateQueries({ queryKey: worksheetKeys.list(ws.data_source_id) })
      await queryClient.invalidateQueries({ queryKey: ['data-sources', 'list'] })
    },
  })
}

export function useUpdateSelection() {
  return useWorksheetMutation(
    ({ id, selected }: { id: string; selected: boolean }) =>
      apiClient.patch<Worksheet>(`/worksheets/${id}/selection`, { is_selected: selected }),
    (v) => v.id,
  )
}

/** headerRow: number = manual, 0 = no header row, null = back to automatic detection. */
export function useUpdateHeader() {
  return useWorksheetMutation(
    ({ id, headerRow }: { id: string; headerRow: number | null }) =>
      apiClient.patch<Worksheet>(`/worksheets/${id}/header`, { header_row: headerRow }),
    (v) => v.id,
  )
}

export function useReprocessWorksheet() {
  return useWorksheetMutation(
    ({ id }: { id: string }) => apiClient.post<Worksheet>(`/worksheets/${id}/reprocess`, {}),
    (v) => v.id,
  )
}
