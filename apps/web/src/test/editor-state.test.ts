import { describe, expect, it } from 'vitest'
import {
  editorReducer,
  findFreeSpot,
  initEditor,
  isDirty,
  layoutsOverlap,
  newWidget,
  type Draft,
  type EditorAction,
  type EditorState,
} from '@/features/dashboards/builder/editor-state'
import type { FilterDefinition } from '@/features/dashboards/types'

const agg = { type: 'aggregation' as const, measures: [{ aggregation: 'count' }] }
const filt = (id: string, over: Partial<FilterDefinition> = {}): FilterDefinition => ({
  id,
  title: 'Region',
  scope: 'dashboard',
  page_id: null,
  widget_id: null,
  worksheet_id: 'ws',
  column_id: 'c',
  filter_type: 'multi_select',
  default_value: null,
  ...over,
})

function base(): Draft {
  const w1 = { ...newWidget('bar', 'A', agg, 'ws', []), id: 'w1' }
  const w2 = { ...newWidget('kpi', 'B', agg, 'ws', [w1.layout]), id: 'w2' }
  return {
    name: 'D',
    description: '',
    filters: [],
    pages: [
      { id: 'p1', name: 'One', description: '', widgets: [w1, w2] },
      { id: 'p2', name: 'Two', description: '', widgets: [] },
    ],
  }
}
const run = (s: EditorState, ...as: EditorAction[]) => as.reduce(editorReducer, s)

describe('editor reducer', () => {
  it('starts clean and becomes dirty after a change', () => {
    const s = initEditor(base())
    expect(isDirty(s)).toBe(false)
    const t = run(s, { type: 'updateWidget', id: 'w1', patch: { title: 'New' } })
    expect(isDirty(t)).toBe(true)
    expect(t.present.pages[0]!.widgets[0]!.title).toBe('New')
  })

  it('ignores no-op changes (no history entry, not dirty)', () => {
    const s = initEditor(base())
    const t = run(s, { type: 'updateWidget', id: 'w1', patch: { title: 'A' } })
    expect(t).toBe(s)
    expect(t.past).toHaveLength(0)
  })

  it('undoes and redoes add, edit, delete, move, resize, page and filter changes', () => {
    let s = initEditor(base())
    const steps: EditorAction[] = [
      {
        type: 'addWidget',
        pageId: 'p2',
        widget: { ...newWidget('pie', 'C', agg, 'ws', []), id: 'w3' },
      },
      { type: 'updateWidget', id: 'w1', patch: { title: 'Edited' } },
      {
        type: 'setLayouts',
        pageId: 'p1',
        items: [{ id: 'w1', layout: { x: 0, y: 0, w: 4, h: 3 } }],
      },
      { type: 'removeWidget', id: 'w2' },
      { type: 'renamePage', id: 'p1', name: 'Renamed' },
      { type: 'addPage', page: { id: 'p3', name: 'Three', description: '', widgets: [] } },
      { type: 'removePage', id: 'p2' },
      { type: 'addFilter', filter: filt('f1') },
      { type: 'removeFilter', id: 'f1' },
    ]
    const snapshots = [s.present]
    for (const a of steps) {
      s = run(s, a)
      snapshots.push(s.present)
    }
    expect(s.past).toHaveLength(steps.length)
    for (let i = steps.length - 1; i >= 0; i--) {
      s = run(s, { type: 'undo' })
      expect(s.present).toEqual(snapshots[i])
    }
    expect(isDirty(s)).toBe(false)
    for (let i = 1; i <= steps.length; i++) {
      s = run(s, { type: 'redo' })
      expect(s.present).toEqual(snapshots[i])
    }
    expect(s.future).toHaveLength(0)
  })

  it('clears redo after a new change following undo', () => {
    let s = run(initEditor(base()), { type: 'updateWidget', id: 'w1', patch: { title: 'X' } })
    s = run(s, { type: 'undo' })
    expect(s.future).toHaveLength(1)
    s = run(s, { type: 'updateWidget', id: 'w1', patch: { title: 'Y' } })
    expect(s.future).toHaveLength(0)
    expect(run(s, { type: 'redo' })).toBe(s)
  })

  it('limits history and ignores undo/redo at the ends', () => {
    let s = initEditor(base())
    expect(run(s, { type: 'undo' })).toBe(s)
    for (let i = 0; i < 70; i++)
      s = run(s, { type: 'updateWidget', id: 'w1', patch: { title: `T${i}` } })
    expect(s.past).toHaveLength(50)
  })

  it('never removes the last page and removes dependants of a deleted page or widget', () => {
    let s = initEditor({
      ...base(),
      filters: [
        filt('fp', { scope: 'page', page_id: 'p1' }),
        filt('fw', { scope: 'widget', widget_id: 'w2' }),
        filt('fd'),
      ],
    })
    s = run(s, { type: 'removeWidget', id: 'w2' })
    expect(s.present.filters.map((f) => f.id)).toEqual(['fp', 'fd'])
    s = run(s, { type: 'removePage', id: 'p1' })
    expect(s.present.filters.map((f) => f.id)).toEqual(['fd'])
    const last = run(s, { type: 'removePage', id: 'p2' })
    expect(last).toBe(s)
    expect(last.present.pages).toHaveLength(1)
  })

  it('reorders pages within bounds', () => {
    let s = initEditor(base())
    s = run(s, { type: 'movePage', id: 'p1', delta: 1 })
    expect(s.present.pages.map((p) => p.id)).toEqual(['p2', 'p1'])
    expect(run(s, { type: 'movePage', id: 'p1', delta: 1 })).toBe(s)
  })

  it('keeps edits made while a save was in flight', () => {
    let s = run(initEditor(base()), { type: 'updateWidget', id: 'w1', patch: { title: 'X' } })
    const requested = s.present
    s = run(s, { type: 'updateWidget', id: 'w1', patch: { title: 'Y' } })
    s = run(s, { type: 'saved', draft: requested, requested })
    expect(s.present.pages[0]!.widgets[0]!.title).toBe('Y')
    expect(isDirty(s)).toBe(true)
  })

  it('marks the baseline after a save without losing history', () => {
    let s = run(initEditor(base()), { type: 'updateWidget', id: 'w1', patch: { title: 'X' } })
    s = run(s, { type: 'saved', draft: s.present, requested: s.present })
    expect(isDirty(s)).toBe(false)
    expect(s.past).toHaveLength(1)
    s = run(s, { type: 'undo' })
    expect(isDirty(s)).toBe(true)
    expect(run(s, { type: 'reset', draft: base() }).past).toHaveLength(0)
  })
})

describe('widget placement', () => {
  it('finds a non-overlapping spot, filling gaps before growing downwards', () => {
    const existing = [{ x: 0, y: 0, w: 6, h: 4 }]
    expect(findFreeSpot(existing, 6, 4)).toEqual({ x: 6, y: 0, w: 6, h: 4 })
    const full = [...existing, { x: 6, y: 0, w: 6, h: 4 }]
    expect(findFreeSpot(full, 6, 4)).toEqual({ x: 0, y: 4, w: 6, h: 4 })
    expect(findFreeSpot([], 20, 2).w).toBe(12)
  })

  it('detects overlapping layouts', () => {
    expect(
      layoutsOverlap([
        { x: 0, y: 0, w: 4, h: 2 },
        { x: 4, y: 0, w: 4, h: 2 },
      ]),
    ).toBe(false)
    expect(
      layoutsOverlap([
        { x: 0, y: 0, w: 4, h: 2 },
        { x: 3, y: 1, w: 4, h: 2 },
      ]),
    ).toBe(true)
  })
})
