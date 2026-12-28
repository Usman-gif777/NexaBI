export const dataSourceKeys = {
  all: ['data-sources'] as const,
  list: (projectId?: string) => ['data-sources', 'list', projectId ?? 'all'] as const,
  detail: (id: string) => ['data-sources', 'detail', id] as const,
}
