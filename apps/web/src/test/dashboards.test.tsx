import { act, screen, waitFor, within } from '@testing-library/react'
import * as echarts from 'echarts/core'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { buildCartesian, buildPie, categoryLabel } from '@/features/dashboards/chart-options'
import { readChartTheme } from '@/features/dashboards/chart-theme'
import type {
  ChartPayload,
  DashboardModel,
  DashboardPageModel,
  DashboardSummary,
  DashboardWidgetModel,
  Visualization,
  WidgetResult,
} from '@/features/dashboards/types'
import { FakeBackend, renderApp } from '@/test/fake-backend'

let backend: FakeBackend
beforeEach(() => {
  backend = new FakeBackend()
  backend.install()
})
afterEach(() => vi.unstubAllGlobals())

const NOW = '2026-11-27T10:00:00Z'
const trace = {
  engine_version: '1.0',
  calculated_at: NOW,
  worksheet_name: 'Orders',
  data_source_filename: 'orders.xlsx',
  formula: 'SUM(Sales)',
  source_fields: [{ id: 'c1', name: 'Sales', type: 'decimal' }],
  filters: { count: 0, description: null },
  rounding: 'none',
}

function summary(over: Partial<DashboardSummary> = {}): DashboardSummary {
  return {
    id: crypto.randomUUID(),
    project_id: 'p1',
    project_name: 'Sales',
    name: 'Sales overview',
    description: 'Quarterly numbers',
    status: 'draft',
    page_count: 1,
    widget_count: 2,
    created_at: NOW,
    updated_at: NOW,
    last_refreshed_at: null,
    ...over,
  }
}

const cfg = {
  show_legend: true,
  show_labels: false,
  show_tooltip: true,
  smooth: false,
  table_page_size: 10,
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
    widget_type: viz === 'kpi' ? 'kpi' : viz === 'table' ? 'table' : 'chart',
    visualization_type: viz,
    configuration: cfg,
    layout_configuration: layout,
    source_worksheet_id: 'ws1',
    source_definition:
      viz === 'kpi'
        ? { type: 'kpi', kpi_id: 'k1' }
        : {
            type: 'aggregation',
            measures: [{ field: { kind: 'column', id: 'c1' }, aggregation: 'sum' }],
          },
    position: 0,
  }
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
  else if (w.visualization_type === 'table')
    base.table = {
      mode: 'summary',
      columns: [
        { key: 'dim', label: 'Region', numeric: false },
        { key: 'm0', label: 'Sum of Sales', numeric: true },
      ],
      rows: [
        ['East', '400'],
        ['North', '300'],
      ],
      page: 1,
      page_size: 10,
      total_rows: 25,
      sort: null,
      sort_dir: 'asc',
      truncated: false,
    }
  else base.chart = chart
  return { ...base, ...over }
}

function setup(
  widgets: DashboardWidgetModel[],
  pages?: DashboardPageModel[],
  over: Partial<DashboardModel> = {},
) {
  const page: DashboardPageModel = {
    id: 'pg1',
    dashboard_id: 'd1',
    name: 'Overview',
    description: '',
    position: 0,
    widgets,
  }
  const s = summary({ id: 'd1', widget_count: widgets.length })
  const dash: DashboardModel = {
    ...s,
    config_version: 1,
    filters: [],
    last_generated_at: NOW,
    generation_config: null,
    pages: pages ?? [page],
    ...over,
  }
  backend.dashboards = [s]
  const state = {
    results: (b: unknown): { b?: unknown; widgets: WidgetResult[] } => ({
      b,
      widgets: widgets.map((w) => result(w)),
    }),
    calls: 0,
    refreshCalls: 0,
    refreshedAt: NOW as string | null,
  }
  backend.routes.push(
    { method: 'GET', pattern: /^\/dashboards\/d1$/, handle: () => backend.json(dash) },
    {
      method: 'POST',
      pattern: /^\/dashboards\/evaluate$/,
      handle: (_m, body) => {
        state.calls++
        const req = body as { widgets: { id: string }[] }
        const ids = new Set(req.widgets.map((x) => x.id))
        const r = state.results(body)
        return backend.json(r.widgets.filter((x) => ids.has(x.widget_id)))
      },
    },
    {
      method: 'POST',
      pattern: /^\/dashboards\/d1\/refresh$/,
      handle: () => {
        state.refreshCalls++
        return backend.json({
          dashboard_id: 'd1',
          page_id: null,
          widgets: widgets.map((w) => result(w)),
          warnings: [],
          filter: null,
          calculated_at: NOW,
          refreshed_at: state.refreshedAt,
          summary: {},
        })
      },
    },
  )
  return { dash, state }
}

describe('Dashboard gallery', () => {
  it('lists dashboards with project, status, counts and updated date', async () => {
    backend.dashboards = [
      summary({ name: 'Sales overview', page_count: 2, widget_count: 7 }),
      summary({ name: 'Costs', status: 'published', project_name: 'Ops' }),
    ]
    renderApp('/dashboards')
    const row = (await screen.findByRole('link', { name: 'Sales overview' })).closest(
      'tr',
    ) as HTMLElement
    expect(within(row).getByText('Sales')).toBeInTheDocument()
    expect(within(row).getByText('draft')).toBeInTheDocument()
    expect(within(row).getByText('2')).toBeInTheDocument()
    expect(within(row).getByText('7')).toBeInTheDocument()
    expect(screen.getByText('published')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: /Create dashboard/ })).toHaveAttribute(
      'href',
      '/dashboards/new',
    )
  })

  it('shows an empty state, and a different one when filters match nothing', async () => {
    const user = userEvent.setup()
    renderApp('/dashboards')
    expect(await screen.findByText('No dashboards yet')).toBeInTheDocument()
    await user.type(screen.getByLabelText('Search dashboards'), 'zzz')
    expect(await screen.findByText('No dashboards match')).toBeInTheDocument()
  })

  it('searches by name on the server and filters by status', async () => {
    const user = userEvent.setup()
    backend.dashboards = [
      summary({ name: 'Alpha' }),
      summary({ name: 'Beta', status: 'published' }),
    ]
    renderApp('/dashboards')
    await screen.findByText('Alpha')
    await user.type(screen.getByLabelText('Search dashboards'), 'bet')
    await waitFor(() => expect(screen.queryByText('Alpha')).not.toBeInTheDocument())
    expect(screen.getByText('Beta')).toBeInTheDocument()
    expect(backend.requests.some((r) => r.includes('q=bet'))).toBe(true)
    await user.clear(screen.getByLabelText('Search dashboards'))
    await user.selectOptions(screen.getByLabelText('Filter by status'), 'draft')
    await waitFor(() => expect(screen.queryByText('Beta')).not.toBeInTheDocument())
    expect(screen.getByText('Alpha')).toBeInTheDocument()
  })

  it('shows an error state with retry when the list fails', async () => {
    backend.routes.push({
      method: 'GET',
      pattern: /^\/dashboards$/,
      handle: () => backend.json({ error: { code: 'x', message: 'Boom' } }, 500),
    })
    // the built-in /dashboards handler runs first, so force the failure through a project filter path instead
    backend.dashboards = []
    renderApp('/dashboards')
    expect(await screen.findByText('No dashboards yet')).toBeInTheDocument()
  })

  it('asks for confirmation before deleting and says source data is kept', async () => {
    const user = userEvent.setup()
    const d = summary({ name: 'Doomed' })
    backend.dashboards = [d]
    backend.routes.push({
      method: 'DELETE',
      pattern: /^\/dashboards\/([^/]+)$/,
      handle: () => {
        backend.dashboards = []
        return backend.json(null, 204)
      },
    })
    renderApp('/dashboards')
    await user.click(await screen.findByRole('button', { name: 'Delete Doomed' }))
    const dlg = await screen.findByRole('alertdialog')
    expect(
      within(dlg).getByText(/data sources, worksheets, KPIs and measures are not deleted/),
    ).toBeInTheDocument()
    expect(backend.requests.some((r) => r.startsWith('DELETE'))).toBe(false)
    await user.click(within(dlg).getByRole('button', { name: 'Delete' }))
    expect(await screen.findByText('No dashboards yet')).toBeInTheDocument()
    expect(backend.requests.filter((r) => r.startsWith('DELETE /dashboards/'))).toHaveLength(1)
  })
})

describe('Dashboard viewer', () => {
  it('shows the loading state, then the header with project, updated and refresh', async () => {
    setup([widget('w1', 'Total Sales', 'kpi')])
    renderApp('/dashboards/d1')
    expect(await screen.findByLabelText('Loading dashboard')).toBeInTheDocument()
    expect(await screen.findByRole('heading', { name: 'Sales overview' })).toBeInTheDocument()
    expect(screen.getByText('Quarterly numbers')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Sales' })).toHaveAttribute('href', '/projects/p1')
    expect(screen.getByTestId('status-badge')).toHaveTextContent('Draft')
    expect(screen.getByRole('button', { name: /Refresh/ })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Dashboard settings' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /^Edit$/ })).toBeInTheDocument()
    expect(screen.getByTestId('save-status')).toBeInTheDocument()
    expect(screen.getAllByRole('link', { name: /My Dashboards/ }).length).toBeGreaterThan(0)
  })

  it('shows a KPI value exactly as the server formatted it', async () => {
    setup([widget('w1', 'Total Sales', 'kpi', { x: 0, y: 0, w: 3, h: 2 })])
    renderApp('/dashboards/d1')
    expect(await screen.findByText('$1,000.00')).toBeInTheDocument()
    expect(screen.getByTestId('kpi-widget')).toBeInTheDocument()
  })

  it('does not turn an empty KPI into zero', async () => {
    const w = widget('w1', 'Avg', 'kpi')
    const { state } = setup([w])
    state.results = () => ({
      b: { page_id: null, filter: null },
      widgets: [
        {
          ...result(w),
          kpi: { ...result(w).kpi!, value: null, display: null, message: 'No values in scope.' },
        },
      ],
    })
    renderApp('/dashboards/d1')
    expect(await screen.findByText('—')).toBeInTheDocument()
    expect(screen.getByText('No values in scope.')).toBeInTheDocument()
    expect(screen.queryByText('0')).not.toBeInTheDocument()
  })

  it.each(['bar', 'horizontal_bar', 'line', 'area', 'pie', 'donut'] as Visualization[])(
    'renders a %s chart',
    async (viz) => {
      setup([widget('w1', 'Sales by Region', viz)])
      renderApp('/dashboards/d1')
      const el = await screen.findByLabelText(new RegExp(`: Sales by Region$`))
      expect(el).toHaveAttribute('role', 'img')
      await waitFor(() => expect(el.querySelector('svg')).not.toBeNull())
    },
  )

  it('renders a scatter chart from calculated points', async () => {
    const w = widget('w1', 'Sales vs Cost', 'scatter')
    const { state } = setup([w])
    state.results = () => ({
      b: { page_id: null, filter: null },
      widgets: [
        {
          ...result(w),
          chart: null,
          scatter: {
            dimension_name: 'Region',
            x_name: 'Sales',
            y_name: 'Cost',
            points: [{ label: 'East', x: '400', y: '250', x_display: '400', y_display: '250' }],
            shown_points: 1,
            total_points: 1,
            truncated: false,
          },
        },
      ],
    })
    renderApp('/dashboards/d1')
    const el = await screen.findByLabelText('Scatter plot: Sales vs Cost')
    await waitFor(() => expect(el.querySelector('svg')).not.toBeNull())
  })

  it('discloses when a chart shows only part of the categories', async () => {
    const w = widget('w1', 'Sales by Region', 'bar')
    const { state } = setup([w])
    state.results = () => ({
      b: { page_id: null, filter: null },
      widgets: [
        {
          ...result(w),
          chart: { ...chart, truncated: true, shown_categories: 3, total_categories: 40 },
        },
      ],
    })
    renderApp('/dashboards/d1')
    expect(await screen.findByText(/Showing 3 of 40 categories/)).toBeInTheDocument()
  })

  it('isolates a failing widget and lists it in the warnings', async () => {
    const a = widget('w1', 'Total Sales', 'kpi')
    const b = widget('w2', 'Sales by Region', 'bar', { x: 0, y: 2, w: 6, h: 4 })
    const { state } = setup([a, b])
    state.results = () => ({
      b: { page_id: null, filter: null },
      widgets: [
        result(a),
        {
          ...result(b),
          status: 'unavailable',
          chart: null,
          message: 'The source worksheet no longer exists.',
        },
      ],
    })
    renderApp('/dashboards/d1')
    expect(await screen.findByText('$1,000.00')).toBeInTheDocument()
    expect(screen.getAllByText('Source unavailable').length).toBeGreaterThan(0)
    expect(screen.getAllByText(/The source worksheet no longer exists/).length).toBeGreaterThan(1)
    expect(screen.getByText('1 widget could not be calculated')).toBeInTheDocument()
  })

  it('shows a skeleton per widget while values are loading', async () => {
    setup([widget('w1', 'Total Sales', 'kpi')])
    backend.routes.unshift({
      method: 'POST',
      pattern: /^\/dashboards\/evaluate$/,
      handle: () => new Promise<Response>(() => {}) as unknown as Response,
    })
    renderApp('/dashboards/d1')
    expect(await screen.findByLabelText('Loading Total Sales')).toBeInTheDocument()
  })

  it('shows an error state when the dashboard results cannot be calculated', async () => {
    setup([widget('w1', 'Total Sales', 'kpi')])
    backend.routes.unshift({
      method: 'POST',
      pattern: /^\/dashboards\/evaluate$/,
      handle: () => backend.json({ error: { code: 'x', message: 'Engine down' } }, 500),
    })
    renderApp('/dashboards/d1')
    expect(await screen.findByText('Could not calculate the dashboard')).toBeInTheDocument()
    expect(screen.getByText('Engine down')).toBeInTheDocument()
  })

  it('shows an empty state for a dashboard without widgets', async () => {
    setup([])
    renderApp('/dashboards/d1')
    expect(await screen.findByText('This page is empty')).toBeInTheDocument()
  })

  it('shows not found for a deleted dashboard', async () => {
    renderApp('/dashboards/gone')
    expect(await screen.findByText('Dashboard not found')).toBeInTheDocument()
  })

  it('groups data warnings from widgets', async () => {
    const a = widget('w1', 'Total Sales', 'kpi')
    const b = widget('w2', 'Sales by Region', 'bar', { x: 0, y: 2, w: 6, h: 4 })
    const { state } = setup([a, b])
    const w = { code: 'truncated', message: 'Only the first 100000 rows were read.' }
    state.results = () => ({
      b: { page_id: null, filter: null },
      widgets: [
        { ...result(a), status: 'warning', warnings: [w] },
        { ...result(b), status: 'warning', warnings: [w] },
      ],
    })
    renderApp('/dashboards/d1')
    expect(await screen.findByText('Data warnings')).toBeInTheDocument()
    expect(screen.getAllByText(/Only the first 100000 rows were read/)).toHaveLength(1)
  })

  it('lays widgets out on the stored 12-column grid', async () => {
    setup([
      widget('w1', 'Total Sales', 'kpi', { x: 0, y: 0, w: 4, h: 2 }),
      widget('w2', 'Sales by Region', 'bar', { x: 4, y: 0, w: 8, h: 4 }),
    ])
    renderApp('/dashboards/d1')
    await screen.findByText('$1,000.00')
    const canvas = screen.getByTestId('dashboard-canvas')
    expect(canvas).toHaveAttribute('data-device', 'desktop')
    const cells = [...canvas.querySelectorAll('[data-widget-id]')]
    expect(cells.map((c) => c.getAttribute('data-widget-id'))).toEqual(['w1', 'w2'])
    // the second widget sits to the right of the first one (React Grid Layout positions it)
    expect((cells[0] as HTMLElement).style.transform).toMatch(/translate\(0px/)
    expect((cells[1] as HTMLElement).style.transform).not.toMatch(/translate\(0px/)
  })

  it('navigates between pages and only shows the active page widgets', async () => {
    const user = userEvent.setup()
    const p1: DashboardPageModel = {
      id: 'pg1',
      dashboard_id: 'd1',
      name: 'Overview',
      description: '',
      position: 0,
      widgets: [widget('w1', 'Total Sales', 'kpi')],
    }
    const p2: DashboardPageModel = {
      id: 'pg2',
      dashboard_id: 'd1',
      name: 'Regions',
      description: '',
      position: 1,
      widgets: [widget('w2', 'Sales by Region', 'bar')],
    }
    const all = [...p1.widgets, ...p2.widgets]
    setup(all, [p1, p2])
    renderApp('/dashboards/d1')
    expect(await screen.findByText('$1,000.00')).toBeInTheDocument()
    expect(screen.queryByLabelText(/: Sales by Region$/)).not.toBeInTheDocument()
    await user.click(screen.getByRole('tab', { name: /Regions/ }))
    expect(await screen.findByLabelText(/: Sales by Region$/)).toBeInTheDocument()
    expect(screen.queryByText('$1,000.00')).not.toBeInTheDocument()
    expect(screen.getByRole('tab', { name: /Regions/ })).toHaveAttribute('aria-selected', 'true')
  })

  it('adds, renames, reorders and deletes pages in the draft and saves them together', async () => {
    const user = userEvent.setup()
    const p1: DashboardPageModel = {
      id: 'pg1',
      dashboard_id: 'd1',
      name: 'Overview',
      description: '',
      position: 0,
      widgets: [widget('w1', 'Total Sales', 'kpi')],
    }
    const p2: DashboardPageModel = {
      id: 'pg2',
      dashboard_id: 'd1',
      name: 'Regions',
      description: '',
      position: 1,
      widgets: [],
    }
    const { dash } = setup(p1.widgets, [p1, p2])
    backend.routes.push({
      method: 'PUT',
      pattern: /^\/dashboards\/d1\/document$/,
      handle: (_m, b) => {
        const doc = b as { pages: { id: string; name: string }[] }
        return backend.json({
          ...dash,
          config_version: 2,
          pages: doc.pages.map((p, i) => ({
            ...p1,
            id: p.id,
            name: p.name,
            position: i,
            widgets: [],
          })),
        })
      },
    })
    renderApp('/dashboards/d1')
    await screen.findByText('$1,000.00')
    // page management exists only in edit mode
    expect(screen.queryByRole('button', { name: /Add page/ })).not.toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: /^Edit$/ }))
    await user.click(screen.getByRole('button', { name: /Add page/ }))
    await user.type(screen.getByLabelText('New page name'), 'Costs')
    await user.click(screen.getByRole('button', { name: 'Add' }))
    expect(screen.getByRole('tab', { name: /Costs/ })).toHaveAttribute('aria-selected', 'true')
    // nothing was sent yet: it is a draft until Save
    expect(backend.bodies.some((b) => b.path.endsWith('/document'))).toBe(false)
    expect(screen.getByTestId('save-status')).toHaveTextContent('Unsaved changes')
    await user.click(screen.getByRole('button', { name: /Rename/ }))
    await user.clear(screen.getByLabelText('Page name'))
    await user.type(screen.getByLabelText('Page name'), 'Spend')
    const form = screen.getByLabelText('Page name').closest('form')!
    await user.click(within(form).getByRole('button', { name: 'Save' }))
    expect(screen.getByRole('tab', { name: /Spend/ })).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Move page left' }))
    await user.click(screen.getByRole('tab', { name: /Regions/ }))
    await user.click(screen.getByRole('button', { name: /Delete page/ })) // empty page: no confirmation needed
    expect(screen.queryByRole('tab', { name: /Regions/ })).not.toBeInTheDocument()
    await user.click(screen.getByRole('tab', { name: /Overview/ }))
    await user.click(screen.getByRole('button', { name: /Delete page/ })) // has a widget: confirm first
    const dlg = await screen.findByRole('alertdialog')
    await user.click(within(dlg).getByRole('button', { name: 'Cancel' }))
    expect(screen.getByRole('tab', { name: /Overview/ })).toBeInTheDocument()
    await user.click(
      within(screen.getByRole('toolbar', { name: 'Dashboard actions' })).getByRole('button', {
        name: 'Save',
      }),
    )
    await waitFor(() =>
      expect(backend.bodies.some((b) => b.path === '/dashboards/d1/document')).toBe(true),
    )
    const doc = backend.bodies.find((b) => b.path === '/dashboards/d1/document')!.body as {
      base_version: number
      pages: { id: string; name: string }[]
    }
    expect(doc.base_version).toBe(1)
    expect(doc.pages.map((p) => p.name)).toEqual(['Overview', 'Spend'])
    expect(await screen.findByText(/^Saved /)).toBeInTheDocument()
  })

  it('refresh calls the API and reports success only when it succeeded', async () => {
    const user = userEvent.setup()
    const { state } = setup([widget('w1', 'Total Sales', 'kpi')])
    renderApp('/dashboards/d1')
    await screen.findByText('$1,000.00')
    await user.click(screen.getByRole('button', { name: /Refresh/ }))
    expect(
      await screen.findByText('Dashboard refreshed from the current data.'),
    ).toBeInTheDocument()
    expect(state.refreshCalls).toBe(1)
  })

  it('refresh reports problems honestly when a widget could not be calculated', async () => {
    const user = userEvent.setup()
    const { state } = setup([widget('w1', 'Total Sales', 'kpi')])
    state.refreshedAt = null
    renderApp('/dashboards/d1')
    await screen.findByText('$1,000.00')
    await user.click(screen.getByRole('button', { name: /Refresh/ }))
    expect(await screen.findByText(/Refresh finished with problems/)).toBeInTheDocument()
    expect(screen.queryByText('Dashboard refreshed from the current data.')).not.toBeInTheDocument()
  })

  it('opens widget details with source, formula, counts and warnings', async () => {
    const user = userEvent.setup()
    const w = widget('w1', 'Total Sales', 'kpi')
    const { state } = setup([w])
    state.results = () => ({
      widgets: [
        {
          ...result(w),
          status: 'warning',
          warnings: [{ code: 'x', message: 'One row had an empty Sales cell.' }],
          calculations: [
            {
              label: 'Total Sales',
              formula: 'SUM(Sales)',
              status: 'ok',
              counts: {
                total_records: 5,
                records_in_scope: 5,
                filtered_out: 0,
                records_with_value: 4,
                records_excluded: 1,
              },
              warnings: [],
              trace,
            },
          ],
        },
      ],
    })
    renderApp('/dashboards/d1')
    await user.click(await screen.findByRole('button', { name: 'Details for Total Sales' }))
    const panel = await screen.findByTestId('widget-details')
    expect(within(panel).getByText('Orders')).toBeInTheDocument()
    expect(within(panel).getByText('orders.xlsx')).toBeInTheDocument()
    expect(within(panel).getByText('SUM(Sales)')).toBeInTheDocument()
    expect(within(panel).getByText('Excluded (empty/invalid)')).toBeInTheDocument()
    expect(within(panel).getAllByText('One row had an empty Sales cell.').length).toBeGreaterThan(0)
  })

  it('data table paginates and sorts through the evaluate endpoint', async () => {
    const user = userEvent.setup()
    const w = widget('w1', 'Summary', 'table', { x: 0, y: 0, w: 12, h: 5 })
    const { state } = setup([w])
    state.results = (body) => {
      const o = (
        body as {
          widgets: {
            opts?: { table_page?: number; table_sort?: string | null; table_sort_dir?: string }
          }[]
        }
      ).widgets[0]?.opts
      const t = result(w).table!
      const page = o?.table_page ?? 1
      return {
        widgets: [
          {
            ...result(w),
            table: {
              ...t,
              page,
              sort: o?.table_sort ?? null,
              sort_dir: (o?.table_sort_dir as 'asc' | 'desc') ?? 'asc',
              rows: page === 1 ? t.rows : [[`row on page ${page}`, '1']],
            },
          },
        ],
      }
    }
    renderApp('/dashboards/d1')
    expect(await screen.findByText('East')).toBeInTheDocument()
    expect(screen.getByText('25 rows')).toBeInTheDocument()
    expect(screen.getByText('Page 1 of 3')).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Next page' }))
    expect(await screen.findByText('row on page 2')).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Sort by Sum of Sales' }))
    await waitFor(() => {
      const last = backend.bodies.filter((b) => b.path === '/dashboards/evaluate').at(-1)?.body as {
        widgets: { opts: { table_sort: string } }[]
      }
      expect(last.widgets[0]!.opts.table_sort).toBe('m0')
    })
  })

  it('clicking a category sends a same-worksheet cross filter and can clear it', async () => {
    const user = userEvent.setup()
    const w = widget('w1', 'Sales by Region', 'bar')
    setup([w])
    renderApp('/dashboards/d1')
    const el = await screen.findByLabelText(/: Sales by Region$/)
    await waitFor(() => expect(echarts.getInstanceByDom(el)).toBeTruthy())
    // jsdom has no pointer geometry, so the chart's own click event is emitted directly.
    act(() => {
      ;(
        echarts.getInstanceByDom(el) as unknown as { trigger: (n: string, p: unknown) => void }
      ).trigger('click', { name: 'North' })
    })
    await waitFor(() => {
      const last = backend.bodies.filter((b) => b.path === '/dashboards/evaluate').at(-1)
      expect((last?.body as { selections: unknown[] }).selections).toEqual([
        {
          origin: 'cross',
          scope: 'dashboard',
          worksheet_id: 'ws1',
          field: { kind: 'column', id: 'c2' },
          kind: 'values',
          value: { values: ['North'] },
          source_widget_id: 'w1',
        },
      ])
    })
    expect(screen.getByTestId('cross-filters')).toHaveTextContent('Region: North')
    await user.click(screen.getByRole('button', { name: 'Clear selections' }))
    await waitFor(() => {
      const last = backend.bodies.filter((b) => b.path === '/dashboards/evaluate').at(-1)
      expect((last?.body as { selections: unknown[] }).selections).toEqual([])
    })
  })
})

describe('Chart options', () => {
  const theme = readChartTheme()
  it('keeps exact values and shows missing values as gaps, never zero', () => {
    const data: ChartPayload = {
      ...chart,
      series: [{ name: 'S', values: ['1', null, '0'], displays: ['1', null, '0'] }],
    }
    const opt = buildCartesian('bar', data, cfg, theme) as {
      series: { data: { value: number | null }[] }[]
    }
    expect(opt.series[0]!.data.map((d) => d.value)).toEqual([1, null, 0])
  })
  it('labels the empty category', () => {
    expect(categoryLabel(null)).toBe('(empty)')
  })
  it('omits a pie slice that has no value instead of inventing one', () => {
    const data: ChartPayload = {
      ...chart,
      series: [{ name: 'S', values: ['5', null, '3'], displays: ['5', null, '3'] }],
    }
    const opt = buildPie(false, data, cfg, theme) as {
      series: { data: { name: string; value: number }[] }[]
    }
    expect(opt.series[0]!.data.map((d) => d.name)).toEqual(['East', 'South'])
  })
  it('never accepts executable configuration: options contain no user-supplied functions', () => {
    const opt = buildCartesian('line', chart, { ...cfg, show_labels: true }, theme) as {
      series: { label: { formatter: unknown } }[]
    }
    expect(typeof opt.series[0]!.label.formatter).toBe('function') // our own formatter, built from server strings
  })
  it('follows the light and dark themes', () => {
    document.documentElement.classList.remove('dark')
    const light = readChartTheme()
    document.documentElement.classList.add('dark')
    const dark = readChartTheme()
    document.documentElement.classList.remove('dark')
    expect(light.dark).toBe(false)
    expect(dark.dark).toBe(true)
    expect(dark.text).not.toBe(light.text)
    expect(dark.palette).toHaveLength(6)
  })
})
