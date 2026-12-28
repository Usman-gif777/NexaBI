import { ApiError } from '@/lib/api-client'

/** What the AI panels share: which project/data source/worksheets the AI may see (names and types only). */
export interface WorkspaceSelection {
  projectId: string
  dataSourceId: string
  worksheetIds: string[]
  aiReady: boolean
  noProjects: boolean
}

export function errorText(e: unknown): string {
  if (e instanceof ApiError) return e.message
  return e instanceof Error ? e.message : 'Something went wrong.'
}
