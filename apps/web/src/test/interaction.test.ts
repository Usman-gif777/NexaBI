import { describe, expect, it } from 'vitest'
import {
  buildDrills,
  buildSelections,
  clearAllCross,
  clearCrossValue,
  clearFilter,
  drillInto,
  drillUp,
  emptyInteraction,
  hasActiveFilters,
  prune,
  resetFilter,
  selectedValues,
  setFilterValue,
  toggleCross,
} from '@/features/dashboards/builder/interaction'
import type { FilterDefinition } from '@/features/dashboards/types'

const def = (over: Partial<FilterDefinition> = {}): FilterDefinition => ({
  id: 'f1',
  title: 'Region',
  scope: 'dashboard',
  page_id: null,
  widget_id: null,
  worksheet_id: 'ws',
  column_id: 'c1',
  filter_type: 'multi_select',
  default_value: { values: ['North'] },
  ...over,
})
const src = { widgetId: 'w1', pageId: 'p1', worksheetId: 'ws', fieldId: 'c1', fieldName: 'Region' }

describe('filter values', () => {
  it('falls back to the saved default, can be cleared and reset', () => {
    let it = emptyInteraction()
    expect(buildSelections([def()], it)[0]!.value).toEqual({ values: ['North'] })
    it = setFilterValue(it, 'f1', { values: ['South', null] })
    expect(buildSelections([def()], it)[0]!.value).toEqual({ values: ['South', null] })
    it = clearFilter(it, 'f1')
    expect(buildSelections([def()], it)).toEqual([]) // cleared overrides the default
    it = resetFilter(it, 'f1')
    expect(buildSelections([def()], it)).toHaveLength(1)
  })

  it('skips empty filters and maps filter types to selection kinds', () => {
    const defs = [
      def({ id: 'a', filter_type: 'text', default_value: { text: ' ' } }),
      def({ id: 'b', filter_type: 'numeric_range', default_value: { min: '5' } }),
      def({
        id: 'c',
        filter_type: 'date_range',
        default_value: { end: '2024-01-31' },
        scope: 'page',
        page_id: 'p1',
      }),
    ]
    const s = buildSelections(defs, emptyInteraction())
    expect(s.map((x) => [x.filter_id, x.kind])).toEqual([
      ['b', 'numeric_range'],
      ['c', 'date_range'],
    ])
    expect(s[1]).toMatchObject({ scope: 'page', page_id: 'p1' })
    expect(buildSelections([def({ worksheet_id: null })], emptyInteraction())).toEqual([])
  })
})

describe('cross-filtering', () => {
  it('toggles categories on and off and supports multi-select', () => {
    let it = toggleCross(emptyInteraction(), src, 'North')
    it = toggleCross(it, src, 'South')
    expect(selectedValues(it, 'w1')).toEqual(['North', 'South'])
    const sels = buildSelections([], it)
    expect(sels).toEqual([
      expect.objectContaining({
        origin: 'cross',
        kind: 'values',
        source_widget_id: 'w1',
        value: { values: ['North', 'South'] },
      }),
    ])
    it = clearCrossValue(it, 'w1', 'North')
    expect(selectedValues(it, 'w1')).toEqual(['South'])
    it = toggleCross(it, src, 'South')
    expect(it.cross).toEqual([])
    expect(hasActiveFilters([], it)).toBe(false)
  })

  it('keeps one selection per widget and clears everything at once', () => {
    let it = toggleCross(emptyInteraction(), src, null)
    it = toggleCross(it, { ...src, widgetId: 'w2' }, 'x')
    expect(it.cross).toHaveLength(2)
    expect(selectedValues(it, 'w1')).toEqual([null])
    expect(hasActiveFilters([], it)).toBe(true)
    expect(clearAllCross(it).cross).toEqual([])
  })
})

describe('drill-down', () => {
  it('drills in, shows the path, goes up and clears the widget selection', () => {
    let it = toggleCross(emptyInteraction(), src, 'EU')
    it = drillInto(it, 'w1', 'EU')
    expect(it.cross).toEqual([])
    it = drillInto(it, 'w1', 'FR')
    expect(buildDrills(it)).toEqual([{ widget_id: 'w1', values: ['EU', 'FR'] }])
    it = drillUp(it, 'w1')
    expect(it.drills.w1).toEqual(['EU'])
    it = drillUp(it, 'w1', 0)
    expect(buildDrills(it)).toEqual([])
  })
})

describe('prune', () => {
  it('drops state of deleted widgets and filters but keeps the object when nothing changed', () => {
    let it = toggleCross(emptyInteraction(), src, 'a')
    it = drillInto(it, 'w2', 'x')
    it = setFilterValue(it, 'f1', { text: 'z' })
    expect(prune(it, new Set(['w1', 'w2']), new Set(['f1']))).toBe(it)
    const p = prune(it, new Set(['w2']), new Set())
    expect(p.cross).toEqual([])
    expect(p.drills).toEqual({ w2: ['x'] })
    expect(p.filterValues).toEqual({})
  })
})
