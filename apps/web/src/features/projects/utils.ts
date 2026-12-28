import type { Project, ProjectStatus } from '@/features/projects/types'

/** Client-side search over already-loaded projects (name + description). */
export function filterProjects(
  projects: Project[],
  query: string,
  status: ProjectStatus | 'all',
): Project[] {
  const needle = query.trim().toLowerCase()
  return projects.filter((p) => {
    if (status !== 'all' && p.status !== status) return false
    if (!needle) return true
    return p.name.toLowerCase().includes(needle) || p.description.toLowerCase().includes(needle)
  })
}

export const PROJECT_SORTS = [
  { value: 'updated_desc', label: 'Recently updated' },
  { value: 'created_desc', label: 'Newest first' },
  { value: 'created_asc', label: 'Oldest first' },
  { value: 'name_asc', label: 'Name (A–Z)' },
  { value: 'sources_desc', label: 'Most data sources' },
] as const

export type ProjectSort = (typeof PROJECT_SORTS)[number]['value']

export function sortProjects(projects: Project[], sort: ProjectSort): Project[] {
  const copy = [...projects]
  const time = (v: string) => new Date(v).getTime()
  switch (sort) {
    case 'updated_desc':
      return copy.sort((a, b) => time(b.updated_at) - time(a.updated_at))
    case 'created_desc':
      return copy.sort((a, b) => time(b.created_at) - time(a.created_at))
    case 'created_asc':
      return copy.sort((a, b) => time(a.created_at) - time(b.created_at))
    case 'name_asc':
      return copy.sort((a, b) => a.name.localeCompare(b.name, undefined, { sensitivity: 'base' }))
    case 'sources_desc':
      return copy.sort((a, b) => b.data_source_count - a.data_source_count)
  }
}
