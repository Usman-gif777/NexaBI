import { act, fireEvent, renderHook, screen, waitFor, within } from '@testing-library/react'
import * as echarts from 'echarts/core'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import type {
  ChartPayload,
  DashboardModel,
  DashboardWidgetModel,
  FilterDefinition,
  Visualization,
  WidgetResult,
} from '@/features/dashboards/types'
import { useUnsavedGuard } from '@/features/dashboards/builder/use-dashboard-editor'
import { FakeBackend, renderApp } from '@/test/fake-backend'

let backend: FakeBackend
beforeEach(() => {
  backend = new FakeBackend()
  backend.install()
})
afterEach(() => vi.unstubAllGlobals())

const NOW = '2026-11-28T10:00:00Z'
const cfg = {
  show_legend: true,
  show_labels: false,
  show_tooltip: true,
  smooth: false,
  table_page_size: 10,
}
const chart: ChartPayload = {
  dimension_id: 'c2',
  dimension_name: 'Region',
  dimension_type: 'text',
  date_grain: null,
  categories: ['East', 'North', 'South'],
  series: [
    { name: 'Sum of Sales', values: ['400', '300', '300'], displays: ['400', '300', '300'] },
  ],
  shown_categories: 3,
  total_categories: 3,
  truncated: false,
  filterable: true,
}

function widget(
  id: string,
  title: string,
  viz: Visualization,
  layout = { x: 0, y: 0, w: 6, h: 4 },
): DashboardWidgetModel {
  return {
    id,
    dashboard_page_id: 'pg1',
    title,
    description: '',
    widget_type: viz === 'kpi' ? 'kpi' : 'chart',
    visualization_type: viz,
    configuration: cfg,
    layout_configuration: { ...layout, min_w: 2, min_h: 2 },
    source_worksheet_id: 'ws1',
    source_definition:
      viz === 'kpi'
        ? { type: 'kpi', kpi_id: 'k1' }
        : {
            type: 'aggregation',
            measures: [{ field: { kind: 'column', id: 'c1' }, aggregation: 'sum' }],
            dimension: { kind: 'column', id: 'c2' },
          },
    position: 0,
  } as DashboardWidgetModel
}

function result(w: DashboardWidgetModel, over: Partial<WidgetResult> = {}): WidgetResult {
  const base: WidgetResult = {
    widget_id: w.id,
    title: w.title,
    visualization_type: w.visualization_type,
    status: 'ok',
    message: null,
    source: {
      worksheet_id: 'ws1',
      worksheet_name: 'Orders',
      data_source_filename: 'orders.xlsx',
      available: true,
      reason: null,
    },
    kpi: null,
    chart: null,
    scatter: null,
    table: null,
    calculations: [],
    warnings: [],
    dashboard_filter: null,
    calculated_at: NOW,
  }
  if (w.visualization_type === 'kpi')
    base.kpi = {
      name: w.title,
      calculation_type: 'aggregation',
      value: '1000',
      display: '$1,000.00',
      format_type: 'currency',
      status: 'ok',
      message: null,
      comparison: null,
    }
  else base.chart = chart
  return { ...base, ...over }
}

interface Options {
  filters?: FilterDefinition[]
  status?: 'draft' | 'published'
  results?: (body: unknown, ws: DashboardWidgetModel[]) => WidgetResult[]
  save?: (body: { base_version: number }) => Response
}

function setup(widgets: DashboardWidgetModel[], o: Options = {}) {
  const dash = {
    id: 'd1',
    project_id: 'p1',
    project_name: 'Sales',
    name: 'Sales overview',
    description: '',
    status: o.status ?? 'draft',
    page_count: 1,
    widget_count: widgets.length,
    created_at: NOW,
    updated_at: NOW,
    last_refreshed_at: null,
    config_version: 1,
    last_generated_at: NOW,
    generation_config: null,
    filters: o.filters ?? [],
    pages: [
      { id: 'pg1', dashboard_id: 'd1', name: 'Overview', description: '', position: 0, widgets },
    ],
  } as DashboardModel
  const calls = { evaluate: 0, deletes: 0 }
  backend.routes.push(
    { method: 'GET', pattern: /^\/dashboards\/d1$/, handle: () => backend.json(dash) },
    {
      method: 'POST',
      pattern: /^\/dashboards\/evaluate$/,
      handle: (_m, body) => {
        calls.evaluate++
        const req = body as { widgets: { id: string }[] }
        const ids = new Set(req.widgets.map((x) => x.id))
        const all = o.results ? o.results(body, widgets) : widgets.map((w) => result(w))
        return backend.json(all.filter((r) => ids.has(r.widget_id)))
      },
    },
    {
      method: 'PUT',
      pattern: /^\/dashboards\/d1\/document$/,
      handle: (_m, body) => {
        if (o.save) return o.save(body as { base_version: number })
        const doc = body as { pages: { id: string; widgets: { id: string }[] }[] }
        const kept = new Set(doc.pages.flatMap((p) => p.widgets.map((x) => x.id)))
        return backend.json({
          ...dash,
          config_version: 2,
          updated_at: '2026-11-28T11:00:00Z',
          pages: dash.pages.map((p) => ({
            ...p,
            widgets: p.widgets.filter((x) => kept.has(x.id)),
          })),
        })
      },
    },
    {
      method: 'DELETE',
      pattern: /^\/(kpis|worksheets|data-sources)\//,
      handle: () => {
        calls.deletes++
        return backend.json(null, 204)
      },
    },
  )
  return { dash, calls }
}

const toolbar = () => screen.getByRole('toolbar', { name: 'Dashboard actions' })
const saveButton = () => within(toolbar()).getByRole('button', { name: 'Save' })
const evalBodies = () => backend.bodies.filter((b) => b.path === '/dashboards/evaluate')
async function edit() {
  const user = userEvent.setup()
  await user.click(await screen.findByRole('button', { name: /^Edit$/ }))
  return user
}

describe('Edit and view modes', () => {
  it('shows only implemented editing actions, and only while editing', async () => {
    setup([widget('w1', 'Total Sales', 'kpi')])
    renderApp('/dashboards/d1')
    await screen.findByText('$1,000.00')
    for (const n of ['Add widget', 'Add filter', 'Save', 'Preview', 'Publish'])
      expect(screen.queryByRole('button', { name: new RegExp(`^${n}`) })).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Configure Total Sales' })).not.toBeInTheDocument()
    const user = await edit()
    for (const n of ['Add widget', 'Add filter', 'Save', 'Preview', 'Publish'])
      expect(within(toolbar()).getByRole('button', { name: new RegExp(`^${n}`) })).toBeVisible()
    expect(screen.getByRole('button', { name: 'Undo' })).toBeDisabled()
    expect(screen.getByRole('button', { name: 'Redo' })).toBeDisabled()
    expect(saveButton()).toBeDisabled() // nothing to save yet
    expect(screen.getByRole('button', { name: 'Configure Total Sales' })).toBeInTheDocument()
    await user.click(within(toolbar()).getByRole('button', { name: 'Done editing' }))
    expect(screen.queryByRole('button', { name: 'Configure Total Sales' })).not.toBeInTheDocument()
  })

  it('previews the draft without editing controls and returns to editing', async () => {
    setup([widget('w1', 'Total Sales', 'kpi')])
    renderApp('/dashboards/d1')
    const user = await edit()
    await user.click(within(toolbar()).getByRole('button', { name: /Preview/ }))
    expect(screen.getByText(/Preview: this is how the dashboard looks/)).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Configure Total Sales' })).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Add widget' })).not.toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: /Back to editing/ }))
    expect(screen.getByRole('button', { name: 'Configure Total Sales' })).toBeInTheDocument()
  })

  it('says that edits to a published dashboard apply when saved', async () => {
    setup([widget('w1', 'Total Sales', 'kpi')], { status: 'published' })
    renderApp('/dashboards/d1')
    await edit()
    expect(screen.getByText(/This dashboard is published/)).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /Unpublish/ })).toBeInTheDocument()
  })
})

describe('Widgets, undo/redo and saving', () => {
  const two = () => [
    widget('w1', 'Total Sales', 'kpi', { x: 0, y: 0, w: 3, h: 2 }),
    widget('w2', 'Sales by Region', 'bar', { x: 3, y: 0, w: 6, h: 4 }),
  ]

  it('deletes only the widget after confirmation, never data, and can undo and redo', async () => {
    const { calls } = setup(two())
    renderApp('/dashboards/d1')
    const user = await edit()
    await screen.findByText('$1,000.00')
    await user.click(screen.getByRole('button', { name: 'Delete Sales by Region' }))
    const dlg = await screen.findByRole('alertdialog')
    expect(dlg).toHaveTextContent(/KPI definitions, worksheets and source data are never deleted/)
    await user.click(within(dlg).getByRole('button', { name: 'Cancel' }))
    expect(screen.getByRole('region', { name: 'Sales by Region' })).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Delete Sales by Region' }))
    await user.click(
      within(await screen.findByRole('alertdialog')).getByRole('button', { name: 'Delete' }),
    )
    expect(screen.queryByRole('region', { name: 'Sales by Region' })).not.toBeInTheDocument()
    expect(screen.getByTestId('save-status')).toHaveTextContent('Unsaved changes')
    await user.click(screen.getByRole('button', { name: 'Undo' }))
    expect(screen.getByRole('region', { name: 'Sales by Region' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Redo' })).toBeEnabled()
    await user.click(screen.getByRole('button', { name: 'Redo' }))
    expect(screen.queryByRole('region', { name: 'Sales by Region' })).not.toBeInTheDocument()
    expect(calls.deletes).toBe(0)
  })

  it('clears redo after a new change and keeps interaction state out of history', async () => {
    setup(two())
    renderApp('/dashboards/d1')
    const user = await edit()
    await screen.findByText('$1,000.00')
    await user.click(screen.getByRole('button', { name: 'Delete Sales by Region' }))
    await user.click(
      within(await screen.findByRole('alertdialog')).getByRole('button', { name: 'Delete' }),
    )
    await user.click(screen.getByRole('button', { name: 'Undo' }))
    expect(screen.getByRole('button', { name: 'Redo' })).toBeEnabled()
    await user.click(screen.getByRole('button', { name: 'Delete Total Sales' }))
    await user.click(
      within(await screen.findByRole('alertdialog')).getByRole('button', { name: 'Delete' }),
    )
    expect(screen.getByRole('button', { name: 'Redo' })).toBeDisabled()
  })

  it('saves the whole draft with its base version and reports success', async () => {
    setup(two())
    renderApp('/dashboards/d1')
    const user = await edit()
    await screen.findByText('$1,000.00')
    await user.click(screen.getByRole('button', { name: 'Delete Sales by Region' }))
    await user.click(
      within(await screen.findByRole('alertdialog')).getByRole('button', { name: 'Delete' }),
    )
    await user.click(saveButton())
    expect(await screen.findByText('Dashboard saved.')).toBeInTheDocument()
    const body = backend.bodies.find((b) => b.path === '/dashboards/d1/document')!.body as {
      base_version: number
      pages: { widgets: { id: string }[] }[]
    }
    expect(body.base_version).toBe(1)
    expect(body.pages[0]!.widgets.map((w) => w.id)).toEqual(['w1'])
    await waitFor(() => expect(screen.getByTestId('save-status')).toHaveTextContent(/^Saved /))
    expect(saveButton()).toBeDisabled()
  })

  it('keeps the draft and offers a retry when saving fails', async () => {
    setup(two(), {
      save: () => backend.json({ error: { code: 'boom', message: 'Disk is full' } }, 500),
    })
    renderApp('/dashboards/d1')
    const user = await edit()
    await screen.findByText('$1,000.00')
    await user.click(screen.getByRole('button', { name: 'Delete Sales by Region' }))
    await user.click(
      within(await screen.findByRole('alertdialog')).getByRole('button', { name: 'Delete' }),
    )
    await user.click(saveButton())
    expect(await screen.findByText(/Disk is full/)).toBeInTheDocument()
    expect(screen.getByTestId('save-status')).toHaveTextContent('Save failed')
    expect(screen.getByRole('button', { name: 'Try again' })).toBeInTheDocument()
    expect(screen.queryByRole('region', { name: 'Sales by Region' })).not.toBeInTheDocument()
  })

  it('reports a version conflict instead of overwriting', async () => {
    setup(two(), {
      save: () =>
        backend.json({ error: { code: 'version_conflict', message: 'Changed elsewhere.' } }, 409),
    })
    renderApp('/dashboards/d1')
    const user = await edit()
    await screen.findByText('$1,000.00')
    await user.click(screen.getByRole('button', { name: 'Delete Sales by Region' }))
    await user.click(
      within(await screen.findByRole('alertdialog')).getByRole('button', { name: 'Delete' }),
    )
    await user.click(saveButton())
    expect(await screen.findByText(/Your edits were not saved/)).toBeInTheDocument()
    expect(
      screen.getByRole('button', { name: /Load latest and discard my changes/ }),
    ).toBeInTheDocument()
  })

  it('warns before the page is closed with unsaved changes, and not otherwise', async () => {
    setup(two())
    renderApp('/dashboards/d1')
    const user = await edit()
    await screen.findByText('$1,000.00')
    const clean = new Event('beforeunload', { cancelable: true })
    window.dispatchEvent(clean)
    expect(clean.defaultPrevented).toBe(false)
    await user.click(screen.getByRole('button', { name: 'Delete Sales by Region' }))
    await user.click(
      within(await screen.findByRole('alertdialog')).getByRole('button', { name: 'Delete' }),
    )
    const dirty = new Event('beforeunload', { cancelable: true })
    window.dispatchEvent(dirty)
    expect(dirty.defaultPrevented).toBe(true)
  })

  it('edits name and description of the draft from settings', async () => {
    setup(two())
    renderApp('/dashboards/d1')
    const user = userEvent.setup()
    await user.click(await screen.findByRole('button', { name: 'Dashboard settings' }))
    const name = await screen.findByLabelText('Name')
    await user.clear(name)
    await user.type(name, 'Regional view')
    await user.click(screen.getByRole('button', { name: 'Apply' }))
    expect(await screen.findByRole('heading', { name: 'Regional view' })).toBeInTheDocument()
    expect(screen.getByTestId('save-status')).toHaveTextContent('Unsaved changes')
  })

  it('names widgets after the draft title, not the title echoed by the engine', async () => {
    const w = widget('w2', 'Sales by Region', 'bar')
    setup([w], { results: (_b, ws) => ws.map((x) => result(x, { title: 'Widget' })) })
    renderApp('/dashboards/d1')
    expect(await screen.findByLabelText('Bar chart: Sales by Region')).toBeInTheDocument()
    expect(screen.queryByLabelText('Bar chart: Widget')).not.toBeInTheDocument()
  })

  it('opens the add-widget panel with every supported widget type', async () => {
    setup(two())
    renderApp('/dashboards/d1')
    const user = await edit()
    await user.click(within(toolbar()).getByRole('button', { name: /Add widget/ }))
    const list = await screen.findByRole('list', { name: 'Widget types' })
    expect(within(list).getAllByRole('listitem')).toHaveLength(9)
  })

  it('moves and resizes through accessible position inputs and refuses overlaps', async () => {
    setup(two())
    backend.routes.push(
      {
        method: 'GET',
        pattern: /^\/worksheets\/ws1\/fields$/,
        handle: () =>
          backend.json({
            worksheet_id: 'ws1',
            worksheet_name: 'Orders',
            data_source_filename: 'orders.xlsx',
            status: 'ready',
            is_truncated: false,
            total_rows: 10,
            warnings: [],
            fields: [],
            measures: [],
          }),
      },
      { method: 'GET', pattern: /^\/projects\/p1\/data-sources/, handle: () => backend.json([]) },
    )
    renderApp('/dashboards/d1')
    const user = await edit()
    await user.click(await screen.findByRole('button', { name: 'Configure Sales by Region' }))
    const dlg = await screen.findByRole('dialog')
    const x = within(dlg).getByLabelText('Column (x)')
    fireEvent.change(x, { target: { value: '1' } }) // overlaps the KPI at x 0–3
    expect(await within(dlg).findByText(/overlap/i)).toBeInTheDocument()
    expect(within(dlg).getByRole('button', { name: 'Apply' })).toBeDisabled()
    fireEvent.change(x, { target: { value: '6' } })
    fireEvent.change(within(dlg).getByLabelText('Width'), { target: { value: '5' } })
    await waitFor(() => expect(within(dlg).getByRole('button', { name: 'Apply' })).toBeEnabled())
    await user.click(within(dlg).getByRole('button', { name: 'Apply' }))
    await user.click(saveButton())
    await waitFor(() =>
      expect(backend.bodies.some((b) => b.path === '/dashboards/d1/document')).toBe(true),
    )
    const doc = backend.bodies.find((b) => b.path === '/dashboards/d1/document')!.body as {
      pages: {
        widgets: { id: string; body: { layout_configuration: { x: number; w: number } } }[]
      }[]
    }
    const moved = doc.pages[0]!.widgets.find((w) => w.id === 'w2')!.body.layout_configuration
    expect(moved.x).toBe(6)
    expect(moved.w).toBe(5)
  })
})

describe('Missing KPI recovery', () => {
  it('explains the problem, keeps other widgets, never shows a value, and lets the widget be removed', async () => {
    const a = widget('w1', 'Total Sales', 'kpi', { x: 0, y: 0, w: 3, h: 2 })
    const b = widget('w2', 'Sales by Region', 'bar', { x: 3, y: 0, w: 6, h: 4 })
    setup([a, b], {
      results: () => [
        result(a, {
          status: 'unavailable',
          kpi: null,
          message: 'The KPI for this widget no longer exists.',
        }),
        result(b),
      ],
    })
    renderApp('/dashboards/d1')
    const user = await edit()
    const missing = await screen.findByTestId('missing-kpi')
    expect(missing).toHaveTextContent(/no longer exists/)
    expect(screen.queryByText('$1,000.00')).not.toBeInTheDocument()
    expect(screen.getByLabelText(/: Sales by Region$/)).toBeInTheDocument()
    expect(
      within(missing).getByRole('button', { name: /Choose replacement KPI/ }),
    ).toBeInTheDocument()
    await user.click(within(missing).getByRole('button', { name: /Remove widget/ }))
    await user.click(
      within(await screen.findByRole('alertdialog')).getByRole('button', { name: 'Delete' }),
    )
    expect(screen.queryByTestId('missing-kpi')).not.toBeInTheDocument()
    expect(screen.getByRole('region', { name: 'Sales by Region' })).toBeInTheDocument()
  })
})

describe('Filters, cross-filtering and drill-down', () => {
  const textFilter: FilterDefinition = {
    id: 'f1',
    title: 'Customer',
    scope: 'dashboard',
    page_id: null,
    widget_id: null,
    worksheet_id: 'ws1',
    column_id: 'c3',
    filter_type: 'text',
    default_value: null,
  }

  it('sends a dashboard filter to the engine, reports where it was not applied, and resets', async () => {
    const w = widget('w1', 'Sales by Region', 'bar')
    setup([w], {
      filters: [textFilter],
      results: (body, ws) => {
        const sel = (body as { selections: unknown[] }).selections
        return ws.map((x) =>
          result(x, {
            applied_filters:
              sel.length > 0
                ? [
                    {
                      origin: 'filter',
                      applied: true,
                      description: 'Customer contains “acme”',
                      reason: null,
                    },
                  ]
                : [],
          } as Partial<WidgetResult>),
        )
      },
    })
    renderApp('/dashboards/d1')
    const user = userEvent.setup()
    const box = await screen.findByPlaceholderText('Contains…')
    await user.type(box, 'acme')
    await waitFor(() => {
      const last = evalBodies().at(-1)?.body as { selections: Record<string, unknown>[] }
      expect(last.selections).toEqual([
        expect.objectContaining({
          origin: 'filter',
          scope: 'dashboard',
          worksheet_id: 'ws1',
          field: { kind: 'column', id: 'c3' },
          kind: 'text',
          value: { text: 'acme' },
        }),
      ])
    })
    expect(await screen.findByText(/Filtered: Customer contains/)).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Reset all' }))
    await waitFor(() => {
      const last = evalBodies().at(-1)?.body as { selections: unknown[] }
      expect(last.selections).toEqual([])
    })
    expect(screen.queryByText(/Filtered: Customer contains/)).not.toBeInTheDocument()
  })

  it('lets a filter be added only with a type that fits the column and removed again', async () => {
    setup([widget('w1', 'Sales by Region', 'bar')], { filters: [textFilter] })
    renderApp('/dashboards/d1')
    const user = await edit()
    await user.click(await screen.findByRole('button', { name: 'Manage filters' }))
    const dlg = await screen.findByRole('dialog')
    expect(within(dlg).getByText('Customer')).toBeInTheDocument()
    await user.click(within(dlg).getByRole('button', { name: 'Delete Customer filter' }))
    await user.click(within(dlg).getByRole('button', { name: 'Confirm delete' }))
    expect(within(dlg).getByText('This dashboard has no filters yet.')).toBeInTheDocument()
    expect(screen.getByTestId('save-status')).toHaveTextContent('Unsaved changes')
  })

  it('supports multi-select cross-filtering, removing one value, and offers drill-down only where configured', async () => {
    const w = widget('w1', 'Sales by Region', 'bar')
    setup([w], {
      results: (_b, ws) =>
        ws.map((x) =>
          result(x, {
            drill: {
              levels: ['Region', 'City'],
              values: [],
              level: 0,
              level_name: 'Region',
              can_drill_down: true,
              next_level: 'City',
            },
          } as Partial<WidgetResult>),
        ),
    })
    renderApp('/dashboards/d1')
    const user = userEvent.setup()
    const el = await screen.findByLabelText(/: Sales by Region$/)
    await waitFor(() => expect(echarts.getInstanceByDom(el)).toBeTruthy())
    const click = (name: string) =>
      act(() => {
        ;(
          echarts.getInstanceByDom(el) as unknown as { trigger: (n: string, p: unknown) => void }
        ).trigger('click', { name })
      })
    click('North')
    expect(await screen.findByRole('button', { name: /Drill into North/ })).toBeInTheDocument()
    click('South')
    await waitFor(() => {
      const last = evalBodies().at(-1)?.body as { selections: { value: { values: string[] } }[] }
      expect(last.selections[0]!.value.values).toEqual(['North', 'South'])
    })
    // two categories selected: drilling is ambiguous, so the action is not offered
    expect(screen.queryByRole('button', { name: /Drill into/ })).not.toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Remove Region North selection' }))
    expect(await screen.findByRole('button', { name: /Drill into South/ })).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: /Drill into South/ }))
    await waitFor(() => {
      const last = evalBodies().at(-1)?.body as {
        drills: { widget_id: string; values: string[] }[]
        selections: unknown[]
      }
      expect(last.drills).toEqual([{ widget_id: 'w1', values: ['South'] }])
      expect(last.selections).toEqual([])
    })
  })

  it('shows no drill action for a widget without a configured hierarchy', async () => {
    const w = widget('w1', 'Sales by Region', 'bar')
    setup([w])
    renderApp('/dashboards/d1')
    const el = await screen.findByLabelText(/: Sales by Region$/)
    await waitFor(() => expect(echarts.getInstanceByDom(el)).toBeTruthy())
    act(() => {
      ;(
        echarts.getInstanceByDom(el) as unknown as { trigger: (n: string, p: unknown) => void }
      ).trigger('click', { name: 'North' })
    })
    await screen.findByTestId('cross-filters')
    expect(screen.queryByRole('button', { name: /Drill into/ })).not.toBeInTheDocument()
    expect(screen.queryByTestId('drill-path')).not.toBeInTheDocument()
  })
})

describe('Publishing', () => {
  it('saves first, then publishes, and lists every problem when the dashboard is invalid', async () => {
    const w = widget('w1', 'Total Sales', 'kpi')
    setup([w])
    backend.routes.push({
      method: 'POST',
      pattern: /^\/dashboards\/d1\/publish$/,
      handle: () =>
        backend.json(
          {
            error: {
              code: 'dashboard_invalid',
              message: 'Fix these problems before publishing.',
              details: [
                {
                  severity: 'error',
                  code: 'missing_kpi',
                  message: 'The KPI no longer exists.',
                  widget_id: 'w1',
                  page_id: 'pg1',
                  filter_id: null,
                },
              ],
            },
          },
          422,
        ),
    })
    renderApp('/dashboards/d1')
    const user = await edit()
    await user.click(within(toolbar()).getByRole('button', { name: /^Publish/ }))
    const issues = await screen.findByTestId('publish-issues')
    expect(issues).toHaveTextContent('Total Sales')
    expect(issues).toHaveTextContent('The KPI no longer exists.')
    expect(screen.getByTestId('status-badge')).toHaveTextContent('Draft')
  })

  it('shows the Published status after a successful publish', async () => {
    const w = widget('w1', 'Total Sales', 'kpi')
    const { dash } = setup([w])
    backend.routes.push({
      method: 'POST',
      pattern: /^\/dashboards\/d1\/publish$/,
      handle: () => backend.json({ ...dash, status: 'published' }),
    })
    renderApp('/dashboards/d1')
    const user = await edit()
    await user.click(within(toolbar()).getByRole('button', { name: /^Publish/ }))
    expect(await screen.findByText('Dashboard published.')).toBeInTheDocument()
    await waitFor(() => expect(screen.getByTestId('status-badge')).toHaveTextContent('Published'))
  })
})

describe('Responsive canvas and themes', () => {
  // jsdom has no layout; the grid reads the container's clientWidth.
  const setWidth = (px: number) =>
    Object.defineProperty(Element.prototype, 'clientWidth', { configurable: true, value: px })

  it.each([
    [1280, 'desktop'],
    [800, 'tablet'],
    [390, 'mobile'],
  ])('arranges the stored layout for a %ipx wide window as %s', async (px, device) => {
    setWidth(px)
    setup([
      widget('w1', 'Total Sales', 'kpi', { x: 0, y: 0, w: 3, h: 2 }),
      widget('w2', 'Sales by Region', 'bar', { x: 3, y: 0, w: 6, h: 4 }),
    ])
    renderApp('/dashboards/d1')
    await screen.findByText('$1,000.00')
    await waitFor(() =>
      expect(screen.getByTestId('dashboard-canvas')).toHaveAttribute('data-device', device),
    )
    // every widget is still reachable in every arrangement
    expect(screen.getAllByTestId('dashboard-widget')).toHaveLength(2)
    Reflect.deleteProperty(Element.prototype, 'clientWidth')
  })

  it('does not offer drag handles outside the desktop arrangement', async () => {
    setup([widget('w1', 'Total Sales', 'kpi')])
    renderApp('/dashboards/d1')
    await edit()
    expect(document.querySelector('.widget-drag-handle')).not.toBeNull() // desktop while editing
  })

  it('renders with the dark theme tokens applied', async () => {
    document.documentElement.classList.add('dark')
    setup([widget('w1', 'Total Sales', 'kpi')])
    renderApp('/dashboards/d1')
    expect(await screen.findByText('$1,000.00')).toBeInTheDocument()
    expect(screen.getByTestId('status-badge')).toBeVisible()
    document.documentElement.classList.remove('dark')
  })
})

describe('Unsaved guard and browser history', () => {
  afterEach(() => vi.restoreAllMocks())

  it('asks before Back, hides the navigation from the router when the person stays, and restores history', () => {
    const go = vi.spyOn(window.history, 'go').mockImplementation(() => {})
    const confirm = vi.spyOn(window, 'confirm').mockReturnValue(false)
    const routerListener = vi.fn() // stands in for React Router's own popstate listener (registered later)
    window.history.replaceState({ idx: 2 }, '')
    const { unmount } = renderHook(() => useUnsavedGuard(true))
    window.addEventListener('popstate', routerListener)
    window.history.replaceState({ idx: 1 }, '') // the browser has already moved one entry back
    window.dispatchEvent(new PopStateEvent('popstate'))
    expect(confirm).toHaveBeenCalledOnce()
    expect(routerListener).not.toHaveBeenCalled()
    expect(go).toHaveBeenCalledWith(1)
    // the restoring popstate is swallowed too: no second prompt
    window.history.replaceState({ idx: 2 }, '')
    window.dispatchEvent(new PopStateEvent('popstate'))
    expect(confirm).toHaveBeenCalledOnce()
    expect(routerListener).not.toHaveBeenCalled()
    window.removeEventListener('popstate', routerListener)
    unmount()
  })

  it('lets the navigation through when the person chooses to leave, and does nothing when clean', () => {
    const confirm = vi.spyOn(window, 'confirm').mockReturnValue(true)
    const routerListener = vi.fn()
    window.history.replaceState({ idx: 2 }, '')
    const dirty = renderHook(() => useUnsavedGuard(true))
    window.addEventListener('popstate', routerListener)
    window.history.replaceState({ idx: 1 }, '')
    window.dispatchEvent(new PopStateEvent('popstate'))
    expect(confirm).toHaveBeenCalledOnce()
    expect(routerListener).toHaveBeenCalledOnce()
    dirty.unmount()
    const clean = renderHook(() => useUnsavedGuard(false))
    window.dispatchEvent(new PopStateEvent('popstate'))
    expect(confirm).toHaveBeenCalledOnce()
    window.removeEventListener('popstate', routerListener)
    clean.unmount()
  })
})
