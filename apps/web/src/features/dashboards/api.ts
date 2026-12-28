import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { apiClient } from '@/lib/api-client'
import type { FieldRef } from '@/features/calculations/types'
import type {
  DashboardList,
  DrillState,
  FilterOptions,
  FilterSelection,
  ValidationReport,
  DashboardModel,
  DashboardPlan,
  DashboardResults,
  DashboardStatus,
  GenerateRequest,
  MeasureSpec,
  Purpose,
  RecommendationResponse,
  WidgetBody,
  WidgetResult,
} from '@/features/dashboards/types'

export const dashKeys = {
  list: (p: object) => ['dashboards', 'list', p] as const,
  detail: (id: string) => ['dashboards', id] as const,
}

export interface ListParams {
  q?: string
  status?: DashboardStatus | ''
  project_id?: string
  page: number
  page_size: number
}

export function useDashboards(params: ListParams) {
  const qs = new URLSearchParams({ page: String(params.page), page_size: String(params.page_size) })
  if (params.q) qs.set('q', params.q)
  if (params.status) qs.set('status', params.status)
  if (params.project_id) qs.set('project_id', params.project_id)
  return useQuery({
    queryKey: dashKeys.list(params),
    queryFn: () => apiClient.get<DashboardList>(`/dashboards?${qs}`),
    placeholderData: keepPreviousData,
    staleTime: 0,
  })
}

export function useDashboard(id: string | undefined) {
  return useQuery({
    queryKey: dashKeys.detail(id ?? ''),
    queryFn: () => apiClient.get<DashboardModel>(`/dashboards/${id}`),
    enabled: Boolean(id),
    staleTime: 0,
  })
}

export function useRefreshDashboard(id: string) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: () => apiClient.post<DashboardResults>(`/dashboards/${id}/refresh`, {}),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['dashboards', id] }),
  })
}

export function useUpdateDashboard(id: string) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (b: { name: string; description: string; status: DashboardStatus }) =>
      apiClient.put<DashboardModel>(`/dashboards/${id}`, b),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['dashboards'] }),
  })
}

export function useDeleteDashboard() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (id: string) => apiClient.delete(`/dashboards/${id}`),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['dashboards'] }),
  })
}

export function useRecommend() {
  return useMutation({
    mutationFn: (b: {
      worksheet_id: string
      purpose: Purpose
      dimension?: FieldRef | null
      measures: MeasureSpec[]
    }) => apiClient.post<RecommendationResponse>('/dashboards/recommendations', b),
  })
}

export function usePlan() {
  return useMutation({
    mutationFn: (b: GenerateRequest) => apiClient.post<DashboardPlan>('/dashboards/plan', b),
  })
}

export function useWidgetPreview() {
  return useMutation({
    mutationFn: (b: { project_id: string; widget: WidgetBody }) =>
      apiClient.post<WidgetResult>('/dashboards/widget-preview', b),
  })
}

export function useGenerate() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (b: GenerateRequest) => apiClient.post<DashboardModel>('/dashboards/generate', b),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['dashboards'] }),
  })
}

/** Recommendation options for one chart selection (deterministic rules on the server). */
export function useRecommendations(
  worksheetId: string,
  purpose: Purpose,
  dimension: FieldRef | null | undefined,
  measures: MeasureSpec[],
) {
  const body = { worksheet_id: worksheetId, purpose, dimension: dimension ?? null, measures }
  return useQuery({
    queryKey: ['dashboards', 'recommend', body] as const,
    queryFn: () => apiClient.post<RecommendationResponse>('/dashboards/recommendations', body),
    staleTime: 0,
    retry: false,
  })
}

/** Calculates a not-yet-saved widget so the wizard can preview real values. Nothing is stored. */
export function useWidgetPreviewQuery(projectId: string, widget: WidgetBody) {
  return useQuery({
    queryKey: ['dashboards', 'preview', projectId, widget] as const,
    queryFn: () =>
      apiClient.post<WidgetResult>('/dashboards/widget-preview', { project_id: projectId, widget }),
    staleTime: 0,
    retry: false,
  })
}

// ------------------------------------------------------------------ Phase 5: builder ----------
export interface EvalWidgetInput {
  id: string
  page_id: string | null
  body: WidgetBody
  opts?: { table_page?: number; table_sort?: string | null; table_sort_dir?: 'asc' | 'desc' } | null
}

export interface DocumentBody {
  base_version: number
  name: string
  description: string
  pages: {
    id: string
    name: string
    description: string
    widgets: { id: string; body: WidgetBody }[]
  }[]
  filters: {
    id: string
    title: string
    scope: string
    page_id: string | null
    widget_id: string | null
    worksheet_id: string
    column_id: string
    filter_type: string
    default_value: unknown
  }[]
}

/** Calculates the (possibly unsaved) widgets of a page with runtime filters and drill state. */
export function useEvaluate(args: {
  projectId: string
  widgets: EvalWidgetInput[]
  selections: FilterSelection[]
  drills: DrillState[]
  enabled: boolean
}) {
  const body = {
    project_id: args.projectId,
    widgets: args.widgets,
    selections: args.selections,
    drills: args.drills,
  }
  return useQuery({
    queryKey: ['dashboards', 'evaluate', body] as const,
    queryFn: () => apiClient.post<WidgetResult[]>('/dashboards/evaluate', body),
    enabled: args.enabled && args.widgets.length > 0,
    staleTime: 0,
    retry: false,
    placeholderData: keepPreviousData,
  })
}

export function useSaveDocument(id: string) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (body: DocumentBody) =>
      apiClient.put<DashboardModel>(`/dashboards/${id}/document`, body),
    onSuccess: (d) => {
      qc.setQueryData(dashKeys.detail(id), d)
      void qc.invalidateQueries({ queryKey: ['dashboards', 'list'] })
    },
  })
}

export function useValidateDashboard(id: string) {
  return useMutation({
    mutationFn: () => apiClient.post<ValidationReport>(`/dashboards/${id}/validate`, {}),
  })
}

export function usePublishDashboard(id: string) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (publish: boolean) =>
      apiClient.post<DashboardModel>(`/dashboards/${id}/${publish ? 'publish' : 'unpublish'}`, {}),
    onSuccess: (d) => {
      qc.setQueryData(dashKeys.detail(id), d)
      void qc.invalidateQueries({ queryKey: ['dashboards', 'list'] })
    },
  })
}

/** Distinct values (bounded) or the min/max of one column, for filter controls. */
export function useFilterOptions(args: {
  worksheetId: string
  columnId: string
  q?: string
  mode: 'categories' | 'range'
  enabled: boolean
}) {
  const body = {
    worksheet_id: args.worksheetId,
    column_id: args.columnId,
    q: args.q || null,
    mode: args.mode,
    limit: 100,
  }
  return useQuery({
    queryKey: ['dashboards', 'filter-options', body] as const,
    queryFn: () => apiClient.post<FilterOptions>('/dashboards/filter-options', body),
    enabled: args.enabled && Boolean(args.worksheetId && args.columnId),
    staleTime: 30_000,
    retry: false,
    placeholderData: keepPreviousData,
  })
}
