import { useMutation } from '@tanstack/react-query'
import { apiClient, fetchBlob } from '@/lib/api-client'
import { safeFilename, saveWithNativeDialog } from '@/lib/desktop'
import type { ExportRecord, ExportRequest } from '@/features/exports/types'

/**
 * Generation is synchronous on the server, so there is no percentage to report: the dialog shows
 * an honest "generating" state. `signal` only stops *waiting* — the server finishes the render and
 * the file expires on its own; it is never presented as a server-side cancel.
 */
export function useCreateExport(dashboardId: string) {
  return useMutation({
    mutationFn: (body: ExportRequest) =>
      apiClient.post<ExportRecord>(`/dashboards/${dashboardId}/export`, body),
  })
}

/**
 * Download a finished export with the session cookie (fetch, then save the blob), so it also works when the
 * API lives on another site than the web app. Throws ApiError (e.g. 404 once the file has expired).
 */
export async function downloadExport(record: ExportRecord): Promise<void> {
  const path = (record.download_url ?? '').replace(/^\/api\/v1/, '')
  const { blob, filename } = await fetchBlob(path)
  const name = safeFilename(filename ?? record.filename ?? 'export')
  if ((await saveWithNativeDialog(name, blob)) !== null) return // desktop: native Save dialog (cancel = nothing saved)
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = name
  document.body.appendChild(a)
  a.click()
  a.remove()
  setTimeout(() => URL.revokeObjectURL(url), 10_000)
}

export function formatBytes(n: number | null): string {
  if (n == null) return ''
  if (n < 1024) return `${n} B`
  if (n < 1024 * 1024) return `${(n / 1024).toFixed(1)} KB`
  return `${(n / 1024 / 1024).toFixed(1)} MB`
}
