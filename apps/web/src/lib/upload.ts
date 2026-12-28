import { API_BASE_URL } from '@/lib/config'
import { ApiError } from '@/lib/api-client'

/**
 * Upload a file with multipart/form-data using XMLHttpRequest, because fetch cannot report
 * upload progress. Errors are normalised into ApiError using the backend error envelope.
 */
export function uploadFile<T>(
  path: string,
  file: File,
  onProgress?: (fraction: number) => void,
): Promise<T> {
  return new Promise<T>((resolve, reject) => {
    const xhr = new XMLHttpRequest()
    xhr.open('POST', `${API_BASE_URL}${path}`)
    xhr.withCredentials = true
    xhr.setRequestHeader('Accept', 'application/json')
    xhr.upload.onprogress = (event) => {
      if (event.lengthComputable) onProgress?.(event.loaded / event.total)
    }
    xhr.onerror = () =>
      reject(
        new ApiError(
          0,
          'network_error',
          'Cannot reach the NexaBI backend. Make sure it is running.',
        ),
      )
    xhr.onload = () => {
      let body: unknown = null
      try {
        body = JSON.parse(xhr.responseText)
      } catch {
        // non-JSON body
      }
      if (xhr.status >= 200 && xhr.status < 300) {
        onProgress?.(1)
        resolve(body as T)
        return
      }
      const err = (body as { error?: { code?: string; message?: string } } | null)?.error
      reject(
        new ApiError(
          xhr.status,
          err?.code ?? 'http_error',
          err?.message ?? `Upload failed with status ${xhr.status}.`,
        ),
      )
    }
    const form = new FormData()
    form.append('file', file, file.name)
    xhr.send(form)
  })
}
