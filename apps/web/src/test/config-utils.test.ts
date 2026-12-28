import { describe, expect, it } from 'vitest'
import {
  defaultOrdering,
  emptyAggregation,
  layoutProblem,
  purposeOf,
  readiness,
  withVisualization,
} from '@/features/dashboards/builder/config-utils'
import { newWidget } from '@/features/dashboards/builder/editor-state'

const agg = (over = {}) => ({
  ...emptyAggregation('bar'),
  measures: [{ aggregation: 'count' }],
  dimension: { kind: 'column' as const, id: 'c1' },
  drill_path: [{ kind: 'column' as const, id: 'c2' }],
  ...over,
})

describe('config helpers', () => {
  it('maps visualizations to a purpose and ordering defaults like the server', () => {
    expect(purposeOf('donut')).toBe('proportions')
    expect(purposeOf('line')).toBe('change_over_time')
    expect(defaultOrdering('line', null)).toMatchObject({ sort_by: 'key', sort_dir: 'asc' })
    expect(defaultOrdering('bar', 'month')).toMatchObject({ sort_by: 'key', limit: 366 })
    expect(defaultOrdering('bar', null)).toMatchObject({
      sort_by: 'value',
      sort_dir: 'desc',
      limit: 12,
    })
  })

  it('changes visualization keeping the data, and drops the drill path where it cannot apply', () => {
    const w = newWidget('bar', 'T', agg(), 'ws', [])
    const pie = withVisualization(w, 'pie')
    expect(pie.source_definition).toMatchObject({ limit: 12, drill_path: [{ id: 'c2' }] })
    const line = withVisualization(w, 'line')
    expect(line.source_definition).toMatchObject({ sort_by: 'key', drill_path: [] })
    expect(line.source_definition).toMatchObject({ dimension: { id: 'c1' } })
  })

  it('reports what is missing before a widget can be applied', () => {
    const base = newWidget('bar', 'T', emptyAggregation('bar'), 'ws', [])
    expect(readiness({ ...base, title: ' ' })).toMatch(/title/)
    expect(readiness(base)).toMatch(/measure/)
    expect(readiness({ ...base, source_definition: agg({ dimension: null }) })).toMatch(/dimension/)
    expect(readiness({ ...base, source_definition: agg() })).toBeNull()
    expect(readiness({ ...base, visualization_type: 'scatter', source_definition: agg() })).toMatch(
      /two measures/,
    )
    const kpi = newWidget('kpi', 'K', { type: 'kpi', kpi_id: '' }, 'ws', [])
    expect(readiness(kpi)).toMatch(/KPI/)
  })

  it('validates a typed position', () => {
    const others = [{ x: 0, y: 0, w: 6, h: 4 }]
    expect(layoutProblem({ x: 6, y: 0, w: 6, h: 4 }, others)).toBeNull()
    expect(layoutProblem({ x: 7, y: 0, w: 6, h: 4 }, others)).toMatch(/12 columns/)
    expect(layoutProblem({ x: 3, y: 1, w: 6, h: 4 }, others)).toMatch(/overlaps/)
    expect(layoutProblem({ x: 6, y: 0, w: 2, h: 2, min_w: 3 }, others)).toMatch(/minimum/)
    expect(layoutProblem({ x: 6, y: 0, w: 0, h: 2 }, others)).toMatch(/at least 1/)
    expect(layoutProblem({ x: 6.5, y: 0, w: 2, h: 2 }, others)).toMatch(/whole/)
  })
})
