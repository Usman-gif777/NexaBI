import { describe, expect, it } from 'vitest'
import { filterProjects } from '@/features/projects/utils'
import { projectFormSchema, type Project } from '@/features/projects/types'

const make = (over: Partial<Project>): Project => ({
  id: crypto.randomUUID(),
  name: 'Sales',
  description: '',
  status: 'active',
  created_at: '2026-01-01T00:00:00Z',
  updated_at: '2026-01-01T00:00:00Z',
  data_source_count: 0,
  total_file_size: 0,
  ...over,
})

describe('filterProjects', () => {
  const projects = [
    make({ name: 'Q4 Sales', description: 'Regional revenue' }),
    make({ name: 'HR Review', status: 'archived' }),
  ]

  it('returns everything for an empty query and "all"', () => {
    expect(filterProjects(projects, '  ', 'all')).toHaveLength(2)
  })
  it('matches name and description case-insensitively', () => {
    expect(filterProjects(projects, 'q4', 'all')).toHaveLength(1)
    expect(filterProjects(projects, 'REVENUE', 'all')).toHaveLength(1)
  })
  it('filters by status', () => {
    expect(filterProjects(projects, '', 'archived').map((p) => p.name)).toEqual(['HR Review'])
  })
})

describe('projectFormSchema', () => {
  it('rejects a blank name', () => {
    const result = projectFormSchema.safeParse({ name: '   ', description: '', status: 'active' })
    expect(result.success).toBe(false)
  })
  it('trims and accepts valid input', () => {
    const result = projectFormSchema.safeParse({
      name: ' A ',
      description: ' d ',
      status: 'active',
    })
    expect(result.success && result.data.name).toBe('A')
  })
  it('rejects an unknown status', () => {
    expect(projectFormSchema.safeParse({ name: 'A', description: '', status: 'x' }).success).toBe(
      false,
    )
  })
})
