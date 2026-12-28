import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { apiClient } from '@/lib/api-client'
import type { Worksheet } from '@/features/worksheets/types'
import type {
  AggregateRequest,
  AggregationResult,
  CatalogField,
  FieldCatalog,
  FormatType,
  KPI,
  KPIConfig,
  KPIResult,
  KPITemplate,
  Measure,
  MeasurePreview,
  Page,
  Validation,
} from '@/features/calculations/types'

export const calcKeys = {
  catalog: (id: string) => ['calc', id, 'catalog'] as const,
  measures: (id: string) => ['calc', id, 'measures'] as const,
  kpis: (id: string) => ['calc', id, 'kpis'] as const,
  templates: ['calc', 'templates'] as const,
  worksheet: (id: string) => ['calc', id, 'worksheet'] as const,
}

export function useCalcWorksheet(id: string) {
  return useQuery({
    queryKey: calcKeys.worksheet(id),
    queryFn: () => apiClient.get<Worksheet>(`/worksheets/${id}`),
    staleTime: 0,
  })
}

export function useFieldCatalog(id: string) {
  return useQuery({
    queryKey: calcKeys.catalog(id),
    queryFn: () => apiClient.get<FieldCatalog>(`/worksheets/${id}/fields`),
    enabled: Boolean(id),
    staleTime: 0,
  })
}

export function useSetRole(worksheetId: string) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({ columnId, role }: { columnId: string; role: 'dimension' | 'measure' | null }) =>
      apiClient.patch<CatalogField>(`/worksheets/${worksheetId}/fields/${columnId}/role`, { role }),
    onSuccess: () => qc.invalidateQueries({ queryKey: calcKeys.catalog(worksheetId) }),
  })
}

export interface MeasureBody {
  name: string
  description?: string | null
  expression: string
  format_type: FormatType
}

export function useMeasureValidate(worksheetId: string) {
  return useMutation({
    mutationFn: (b: { expression: string; name?: string; exclude_measure_id?: string }) =>
      apiClient.post<Validation>(`/worksheets/${worksheetId}/measures/validate`, b),
  })
}

export function useMeasurePreview(worksheetId: string) {
  return useMutation({
    mutationFn: (b: { expression: string; name?: string; exclude_measure_id?: string }) =>
      apiClient.post<MeasurePreview>(`/worksheets/${worksheetId}/measures/preview`, b),
  })
}

export function useSaveMeasure(worksheetId: string) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({ id, body }: { id?: string; body: MeasureBody }) =>
      id
        ? apiClient.put<Measure>(`/measures/${id}`, body)
        : apiClient.post<Measure>(`/worksheets/${worksheetId}/measures`, body),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['calc', worksheetId] }),
  })
}

export function useDeleteMeasure(worksheetId: string) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (id: string) => apiClient.delete(`/measures/${id}`),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['calc', worksheetId] }),
  })
}

export function useAggregate(worksheetId: string) {
  return useMutation({
    mutationFn: (b: AggregateRequest) =>
      apiClient.post<AggregationResult>(`/worksheets/${worksheetId}/aggregate`, b),
  })
}

export function useKpiTemplates() {
  return useQuery({
    queryKey: calcKeys.templates,
    queryFn: () => apiClient.get<KPITemplate[]>('/kpi-templates'),
    staleTime: Infinity,
  })
}

export function useKpis(worksheetId: string) {
  return useQuery({
    queryKey: calcKeys.kpis(worksheetId),
    queryFn: () => apiClient.get<Page<KPI>>(`/worksheets/${worksheetId}/kpis?page_size=100`),
    enabled: Boolean(worksheetId),
    staleTime: 0,
  })
}

export interface KpiBody {
  name: string
  description?: string | null
  format_type: FormatType
  configuration: KPIConfig
}

export function useKpiPreview(worksheetId: string) {
  return useMutation({
    mutationFn: (b: { format_type: FormatType; configuration: KPIConfig }) =>
      apiClient.post<KPIResult>(`/worksheets/${worksheetId}/kpis/preview`, b),
  })
}

export function useSaveKpi(worksheetId: string) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({ id, body }: { id?: string; body: KpiBody }) =>
      id
        ? apiClient.put<KPI>(`/kpis/${id}`, body)
        : apiClient.post<KPI>(`/worksheets/${worksheetId}/kpis`, body),
    onSuccess: () => qc.invalidateQueries({ queryKey: calcKeys.kpis(worksheetId) }),
  })
}

export function useDeleteKpi(worksheetId: string) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (id: string) => apiClient.delete(`/kpis/${id}`),
    onSuccess: () => qc.invalidateQueries({ queryKey: calcKeys.kpis(worksheetId) }),
  })
}

export function useCalculateKpi() {
  return useMutation({
    mutationFn: (id: string) => apiClient.post<KPIResult>(`/kpis/${id}/calculate`, {}),
  })
}
