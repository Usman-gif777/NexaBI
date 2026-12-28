import { useMutation, useQuery } from '@tanstack/react-query'
import { apiClient } from '@/lib/api-client'

export interface TemplateSlot {
  key: string
  label: string
  kind: 'numeric' | 'categorical' | 'date'
  required: boolean
  help: string
}

export interface DashboardTemplate {
  id: string
  name: string
  description: string
  icon: string
  notes: string
  slots: TemplateSlot[]
  kpi_count: number
  chart_count: number
}

export interface TemplateRequest {
  project_id: string
  worksheet_id: string
  mapping: Record<string, string>
  name?: string
}

export interface PlannedItem {
  kind: 'kpi' | 'chart'
  title: string
}
export interface SkippedItem extends PlannedItem {
  reason: string
}
export interface TemplatePreview {
  template_id: string
  kpis: PlannedItem[]
  charts: PlannedItem[]
  skipped: SkippedItem[]
}

export function useDashboardTemplates() {
  return useQuery({
    queryKey: ['dashboard-templates'],
    queryFn: () => apiClient.get<DashboardTemplate[]>('/dashboard-templates'),
    staleTime: 5 * 60_000,
  })
}

export function useTemplatePreview() {
  return useMutation({
    mutationFn: ({ id, body }: { id: string; body: TemplateRequest }) =>
      apiClient.post<TemplatePreview>(`/dashboard-templates/${id}/preview`, body),
  })
}

export function useApplyTemplate() {
  return useMutation({
    mutationFn: ({ id, body }: { id: string; body: TemplateRequest }) =>
      apiClient.post<{ id: string }>(`/dashboard-templates/${id}/apply`, body),
  })
}

/** Which column types may fill a slot of each kind (mirrors the server's check; the server stays the authority). */
export const KIND_TYPES: Record<TemplateSlot['kind'], string[]> = {
  numeric: ['integer', 'decimal', 'currency', 'percentage'],
  categorical: ['text', 'boolean', 'integer'],
  date: ['date', 'datetime'],
}
