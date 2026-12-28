import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { publicClient } from '@/lib/api-client'
import type {
  TableQuery,
  WidgetResult,
  Layout,
  WidgetConfiguration,
} from '@/features/dashboards/types'
import type {
  FilterType,
  FilterValue,
  FilterScope,
  Visualization,
} from '@/features/dashboards/types'

export interface PublicWidget {
  id: string
  title: string
  description: string
  visualization_type: Visualization
  configuration: WidgetConfiguration
  layout_configuration: Layout
  position: number
}
export interface PublicPage {
  id: string
  name: string
  description: string
  position: number
  widgets: PublicWidget[]
}
export interface PublicFilter {
  id: string
  title: string
  filter_type: FilterType
  scope: FilterScope
  page_id: string | null
  widget_id: string | null
  default_value: FilterValue | null
}
export interface PublicDashboard {
  name: string
  description: string
  last_refreshed_at: string | null
  pages: PublicPage[]
  filters: PublicFilter[]
  link_expires_at: string | null
  read_only: boolean
}
export interface PublicResults {
  page_id: string | null
  widgets: WidgetResult[]
  warnings: { widget_id: string; widget_title: string; severity: string; message: string }[]
  calculated_at: string
}

// The password lives in memory only (never in the URL or storage; the cache is dropped immediately, gcTime 0).
const hdr = (password: string | null) => (password ? { 'X-Share-Password': password } : undefined)
const base = (token: string) => `/public/dashboards/${encodeURIComponent(token)}`

export function usePublicDashboard(token: string, password: string | null) {
  return useQuery({
    queryKey: ['public', token, 'dashboard', password ?? ''],
    queryFn: () => publicClient.get<PublicDashboard>(base(token), hdr(password)),
    retry: false,
    staleTime: 0,
    gcTime: 0,
  })
}

export function usePublicResults(
  token: string,
  password: string | null,
  pageId: string | null,
  enabled: boolean,
) {
  return useQuery({
    queryKey: ['public', token, 'results', pageId],
    queryFn: () =>
      publicClient.post<PublicResults>(
        `${base(token)}/results`,
        { page_id: pageId, filters: [] },
        hdr(password),
      ),
    enabled,
    retry: false,
    staleTime: 30_000,
    gcTime: 0,
  })
}

export function usePublicTable(
  token: string,
  password: string | null,
  widgetId: string,
  q: TableQuery | undefined,
) {
  return useQuery({
    queryKey: ['public', token, 'table', widgetId, q],
    queryFn: () =>
      publicClient.post<WidgetResult>(
        `${base(token)}/widgets/${widgetId}/results`,
        {
          filters: [],
          table_page: q?.page ?? 1,
          table_sort: q?.sort ?? null,
          table_sort_dir: q?.dir ?? 'asc',
        },
        hdr(password),
      ),
    enabled: Boolean(q),
    retry: false,
    placeholderData: keepPreviousData,
    gcTime: 0,
  })
}
