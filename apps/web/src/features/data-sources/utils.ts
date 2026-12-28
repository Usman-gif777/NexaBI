import { ACCEPTED_EXTENSIONS, MAX_UPLOAD_SIZE_MB } from '@/lib/config'
import type { DataSource, DataSourceFileType } from '@/features/data-sources/types'

export const DATA_SOURCE_SORTS = [
  { value: 'created_desc', label: 'Newest first' },
  { value: 'created_asc', label: 'Oldest first' },
  { value: 'name_asc', label: 'Name (A–Z)' },
  { value: 'size_desc', label: 'Largest first' },
] as const

export type DataSourceSort = (typeof DATA_SOURCE_SORTS)[number]['value']

export interface DataSourceFilters {
  query: string
  projectId: string | 'all'
  fileType: DataSourceFileType | 'all'
}

export function filterDataSources(items: DataSource[], f: DataSourceFilters): DataSource[] {
  const needle = f.query.trim().toLowerCase()
  return items.filter((d) => {
    if (f.projectId !== 'all' && d.project_id !== f.projectId) return false
    if (f.fileType !== 'all' && d.file_extension !== f.fileType) return false
    if (!needle) return true
    return (
      d.original_filename.toLowerCase().includes(needle) ||
      d.project_name.toLowerCase().includes(needle)
    )
  })
}

export function sortDataSources(items: DataSource[], sort: DataSourceSort): DataSource[] {
  const copy = [...items]
  const time = (v: string) => new Date(v).getTime()
  switch (sort) {
    case 'created_desc':
      return copy.sort((a, b) => time(b.created_at) - time(a.created_at))
    case 'created_asc':
      return copy.sort((a, b) => time(a.created_at) - time(b.created_at))
    case 'name_asc':
      return copy.sort((a, b) =>
        a.original_filename.localeCompare(b.original_filename, undefined, { sensitivity: 'base' }),
      )
    case 'size_desc':
      return copy.sort((a, b) => b.file_size - a.file_size)
  }
}

/** Fast client-side pre-check for friendlier feedback. The backend remains the authority. */
export function validateFileForUpload(file: File): string | null {
  const ext = file.name.includes('.') ? file.name.split('.').pop()!.toLowerCase() : ''
  if (!(ACCEPTED_EXTENSIONS as readonly string[]).includes(ext)) {
    return 'Unsupported file type. Use .xlsx, .xls or .csv.'
  }
  if (file.size === 0) return 'The file is empty.'
  if (file.size > MAX_UPLOAD_SIZE_MB * 1024 * 1024) {
    return `The file exceeds the ${MAX_UPLOAD_SIZE_MB} MB limit.`
  }
  return null
}
