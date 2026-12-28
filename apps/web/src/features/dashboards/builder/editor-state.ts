import type {
  DashboardModel,
  DashboardWidgetModel,
  FilterDefinition,
  Layout,
  SourceDefinition,
  Visualization,
  WidgetBody,
  WidgetConfiguration,
} from '@/features/dashboards/types'
import { DEFAULT_NUMBER_FORMAT, GRID_COLUMNS } from '@/features/dashboards/types'

/**
 * The editable dashboard *configuration* (never data). One immutable snapshot per history step;
 * snapshots share unchanged objects so undo/redo history stays cheap.
 */
export interface DraftWidget {
  id: string
  title: string
  description: string
  visualization_type: Visualization
  source_worksheet_id: string | null
  source_definition: SourceDefinition
  configuration: WidgetConfiguration
  layout: Layout
}

export interface DraftPage {
  id: string
  name: string
  description: string
  widgets: DraftWidget[]
}

export interface Draft {
  name: string
  description: string
  pages: DraftPage[]
  filters: FilterDefinition[]
}

export interface EditorState {
  present: Draft
  past: Draft[]
  future: Draft[]
  /** Last state known to be stored on the server (dirty = present differs from it). */
  saved: Draft
}

export const HISTORY_LIMIT = 50
export const DEFAULT_CONFIGURATION: WidgetConfiguration = {
  show_legend: true,
  show_labels: false,
  show_tooltip: true,
  smooth: false,
  table_page_size: 10,
  number_format: DEFAULT_NUMBER_FORMAT,
}

export function newId(): string {
  return crypto.randomUUID()
}

// ------------------------------------------------------------------ conversion --------------
export function draftFromModel(d: DashboardModel): Draft {
  return {
    name: d.name,
    description: d.description,
    filters: (d.filters ?? []).map((f) => ({ ...f })),
    pages: d.pages.map((p) => ({
      id: p.id,
      name: p.name,
      description: p.description,
      widgets: p.widgets.map(widgetFromModel),
    })),
  }
}

/** A server-validated document (an accepted AI proposal) as an editable draft. */
export function draftFromDocument(doc: {
  name: string
  description: string
  pages: {
    id: string
    name: string
    description: string
    widgets: { id: string; body: WidgetBody }[]
  }[]
  filters: Record<string, unknown>[]
}): Draft {
  return {
    name: doc.name,
    description: doc.description,
    filters: doc.filters.map((f) => ({ ...f }) as unknown as FilterDefinition),
    pages: doc.pages.map((p) => {
      const placed: Layout[] = []
      return {
        id: p.id,
        name: p.name,
        description: p.description,
        widgets: p.widgets.map((w) => {
          const size = DEFAULT_SIZE[w.body.visualization_type]
          const layout = w.body.layout_configuration ?? findFreeSpot(placed, size.w, size.h)
          placed.push(layout)
          return {
            id: w.id,
            title: w.body.title,
            description: w.body.description ?? '',
            visualization_type: w.body.visualization_type,
            source_worksheet_id: w.body.source_worksheet_id ?? null,
            source_definition: w.body.source_definition,
            configuration: { ...DEFAULT_CONFIGURATION, ...w.body.configuration },
            layout,
          }
        }),
      }
    }),
  }
}

function widgetFromModel(w: DashboardWidgetModel): DraftWidget {
  return {
    id: w.id,
    title: w.title,
    description: w.description,
    visualization_type: w.visualization_type,
    source_worksheet_id: w.source_worksheet_id,
    source_definition: w.source_definition,
    configuration: { ...DEFAULT_CONFIGURATION, ...w.configuration },
    layout: w.layout_configuration,
  }
}

export function bodyOf(w: DraftWidget, withLayout = true): WidgetBody {
  return {
    title: w.title,
    description: w.description,
    visualization_type: w.visualization_type,
    source_worksheet_id: w.source_worksheet_id,
    source_definition: w.source_definition,
    configuration: w.configuration,
    layout_configuration: withLayout ? w.layout : null,
  }
}

export function sameDraft(a: Draft, b: Draft): boolean {
  return a === b || JSON.stringify(a) === JSON.stringify(b)
}

export const isDirty = (s: EditorState) => !sameDraft(s.present, s.saved)

// ------------------------------------------------------------------ placement ----------------
export const DEFAULT_SIZE: Record<Visualization, { w: number; h: number }> = {
  kpi: { w: 3, h: 2 },
  bar: { w: 6, h: 4 },
  horizontal_bar: { w: 6, h: 4 },
  line: { w: 6, h: 4 },
  area: { w: 6, h: 4 },
  pie: { w: 4, h: 4 },
  donut: { w: 4, h: 4 },
  scatter: { w: 6, h: 4 },
  table: { w: 12, h: 5 },
}

const overlaps = (a: Layout, b: Layout) =>
  a.x < b.x + b.w && b.x < a.x + a.w && a.y < b.y + b.h && b.y < a.y + a.h

/** First free spot (top to bottom, left to right) for a new widget; never overlaps. */
export function findFreeSpot(existing: Layout[], w: number, h: number): Layout {
  const width = Math.min(w, GRID_COLUMNS)
  const bottom = existing.reduce((m, l) => Math.max(m, l.y + l.h), 0)
  for (let y = 0; y <= bottom; y++) {
    for (let x = 0; x + width <= GRID_COLUMNS; x++) {
      const cand = { x, y, w: width, h }
      if (!existing.some((l) => overlaps(cand, l))) return cand
    }
  }
  return { x: 0, y: bottom, w: width, h }
}

export function layoutsOverlap(layouts: Layout[]): boolean {
  return layouts.some((a, i) => layouts.slice(i + 1).some((b) => overlaps(a, b)))
}

// ------------------------------------------------------------------ actions ------------------
export type EditorAction =
  | { type: 'addWidget'; pageId: string; widget: DraftWidget }
  | { type: 'updateWidget'; id: string; patch: Partial<Omit<DraftWidget, 'id'>> }
  | { type: 'removeWidget'; id: string }
  | { type: 'setLayouts'; pageId: string; items: { id: string; layout: Layout }[] }
  | { type: 'addPage'; page: DraftPage }
  | { type: 'renamePage'; id: string; name: string }
  | { type: 'removePage'; id: string }
  | { type: 'movePage'; id: string; delta: -1 | 1 }
  | { type: 'addFilter'; filter: FilterDefinition }
  | { type: 'updateFilter'; filter: FilterDefinition }
  | { type: 'removeFilter'; id: string }
  | { type: 'setDetails'; name: string; description: string }
  | { type: 'undo' }
  | { type: 'redo' }
  | { type: 'saved'; draft: Draft; requested: Draft }
  | { type: 'reset'; draft: Draft }
  | { type: 'replaceDraft'; draft: Draft }

export function initEditor(draft: Draft): EditorState {
  return { present: draft, past: [], future: [], saved: draft }
}

function commit(s: EditorState, next: Draft): EditorState {
  if (sameDraft(next, s.present)) return s
  return {
    ...s,
    present: next,
    past: [...s.past, s.present].slice(-HISTORY_LIMIT),
    future: [], // a new change after undo clears redo
  }
}

const mapWidgets = (d: Draft, fn: (w: DraftWidget) => DraftWidget): Draft => ({
  ...d,
  pages: d.pages.map((p) => ({ ...p, widgets: p.widgets.map(fn) })),
})

export function editorReducer(s: EditorState, a: EditorAction): EditorState {
  const d = s.present
  switch (a.type) {
    case 'replaceDraft':
      return commit(s, a.draft) // one history step: a single undo restores the previous draft
    case 'addWidget':
      return commit(s, {
        ...d,
        pages: d.pages.map((p) =>
          p.id === a.pageId ? { ...p, widgets: [...p.widgets, a.widget] } : p,
        ),
      })
    case 'updateWidget':
      return commit(
        s,
        mapWidgets(d, (w) => (w.id === a.id ? { ...w, ...a.patch } : w)),
      )
    case 'removeWidget':
      return commit(s, {
        ...d,
        pages: d.pages.map((p) => ({ ...p, widgets: p.widgets.filter((w) => w.id !== a.id) })),
        filters: d.filters.filter((f) => f.widget_id !== a.id),
      })
    case 'setLayouts': {
      const by = new Map(a.items.map((i) => [i.id, i.layout]))
      return commit(s, {
        ...d,
        pages: d.pages.map((p) =>
          p.id === a.pageId
            ? {
                ...p,
                widgets: p.widgets.map((w) => (by.has(w.id) ? { ...w, layout: by.get(w.id)! } : w)),
              }
            : p,
        ),
      })
    }
    case 'addPage':
      return commit(s, { ...d, pages: [...d.pages, a.page] })
    case 'renamePage':
      return commit(s, {
        ...d,
        pages: d.pages.map((p) => (p.id === a.id ? { ...p, name: a.name } : p)),
      })
    case 'removePage': {
      if (d.pages.length <= 1) return s // the last page can never be removed
      const gone = d.pages.find((p) => p.id === a.id)
      if (!gone) return s
      const widgetIds = new Set(gone.widgets.map((w) => w.id))
      return commit(s, {
        ...d,
        pages: d.pages.filter((p) => p.id !== a.id),
        filters: d.filters.filter(
          (f) => f.page_id !== a.id && !(f.widget_id && widgetIds.has(f.widget_id)),
        ),
      })
    }
    case 'movePage': {
      const i = d.pages.findIndex((p) => p.id === a.id)
      const j = i + a.delta
      if (i < 0 || j < 0 || j >= d.pages.length) return s
      const pages = [...d.pages]
      ;[pages[i], pages[j]] = [pages[j]!, pages[i]!]
      return commit(s, { ...d, pages })
    }
    case 'addFilter':
      return commit(s, { ...d, filters: [...d.filters, a.filter] })
    case 'updateFilter':
      return commit(s, {
        ...d,
        filters: d.filters.map((f) => (f.id === a.filter.id ? a.filter : f)),
      })
    case 'removeFilter':
      return commit(s, { ...d, filters: d.filters.filter((f) => f.id !== a.id) })
    case 'setDetails':
      return commit(s, { ...d, name: a.name, description: a.description })
    case 'undo': {
      const prev = s.past.at(-1)
      if (!prev) return s
      return { ...s, present: prev, past: s.past.slice(0, -1), future: [d, ...s.future] }
    }
    case 'redo': {
      const [next, ...rest] = s.future
      if (!next) return s
      return { ...s, present: next, past: [...s.past, d], future: rest }
    }
    case 'saved':
      // The baseline is now what the server returned. If nothing was edited while the request was
      // in flight, adopt the server's normalised copy; otherwise keep the newer edits (still dirty).
      return {
        ...s,
        saved: a.draft,
        present: sameDraft(a.requested, s.present) ? a.draft : s.present,
      }
    case 'reset':
      return initEditor(a.draft)
  }
}

export function newWidget(
  viz: Visualization,
  title: string,
  source: SourceDefinition,
  worksheetId: string | null,
  existing: Layout[],
): DraftWidget {
  const size = DEFAULT_SIZE[viz]
  return {
    id: newId(),
    title,
    description: '',
    visualization_type: viz,
    source_worksheet_id: worksheetId,
    source_definition: source,
    configuration: { ...DEFAULT_CONFIGURATION },
    layout: { ...findFreeSpot(existing, size.w, size.h), min_w: 2, min_h: 2 },
  }
}
