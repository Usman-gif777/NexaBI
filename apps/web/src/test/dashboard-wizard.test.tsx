import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import type { CatalogField, FieldCatalog, KPI } from '@/features/calculations/types'
import type {
  DashboardPlan,
  RecommendationResponse,
  Visualization,
  WidgetResult,
} from '@/features/dashboards/types'
import type { Worksheet } from '@/features/worksheets/types'
import { FakeBackend, renderApp } from '@/test/fake-backend'

let backend: FakeBackend
beforeEach(() => {
  backend = new FakeBackend()
  backend.install()
})
afterEach(() => vi.unstubAllGlobals())

const NOW = '2026-11-27T10:00:00Z'
const field = (
  id: string,
  name: string,
  type: string,
  role: 'dimension' | 'measure',
): CatalogField => ({
  id,
  name,
  column_reference: id,
  data_type: type,
  suggested_role: role,
  suggestion_reasons: [],
  role,
  role_source: 'suggested',
  allowed_roles: [],
  usable: true,
  notes: [],
  missing_count: 0,
  distinct_count: 3,
  value_unit: null,
  filter_operators: [],
  aggregations: role === 'measure' ? ['sum', 'avg'] : ['count_distinct'],
})

const OPTIONS: Visualization[] = [
  'bar',
  'horizontal_bar',
  'line',
  'area',
  'pie',
  'donut',
  'scatter',
  'table',
  'kpi',
]
function recommend(valid: Visualization[], best: Visualization): RecommendationResponse {
  return {
    purpose: 'compare_categories',
    recommended: best,
    dimension_type: 'text',
    category_count: 3,
    default_date_grain: null,
    options: OPTIONS.map((v) => ({
      visualization: v,
      recommended: v === best,
      valid: valid.includes(v),
      reason: valid.includes(v)
        ? `${v} suits this data.`
        : `${v} cannot show this data: its categories have no natural order.`,
      warnings: [],
    })),
  }
}

function setup(opts: { kpis?: KPI[]; catalogWarnings?: string[] } = {}) {
  const p = backend.addProject({ name: 'Sales' })
  const ds = backend.addDataSource(p, { original_filename: 'orders.xlsx', status: 'processed' })
  const ws: Worksheet = {
    id: 'ws1',
    data_source_id: ds.id,
    name: 'Orders',
    position: 0,
    is_hidden: false,
    is_selected: true,
    status: 'processed',
    error_message: null,
    detected_header_row: 1,
    header_row: 1,
    header_source: 'detected',
    header_confidence: 1,
    needs_header_confirmation: false,
    total_rows: 5,
    total_columns: 3,
    is_truncated: false,
    updated_at: NOW,
  }
  backend.worksheets = [ws]
  const catalog: FieldCatalog = {
    worksheet_id: 'ws1',
    worksheet_name: 'Orders',
    data_source_filename: 'orders.xlsx',
    status: 'processed',
    is_truncated: false,
    total_rows: 5,
    warnings: opts.catalogWarnings ?? [],
    fields: [
      field('c1', 'Region', 'text', 'dimension'),
      field('c2', 'Sales', 'decimal', 'measure'),
    ],
    measures: [],
  }
  const kpis: KPI[] = opts.kpis ?? [
    {
      id: 'k1',
      name: 'Total Sales',
      description: null,
      calculation_type: 'aggregation',
      configuration: {
        type: 'aggregation',
        value: { field: { kind: 'column', id: 'c2' }, aggregation: 'sum' },
      },
      format_type: 'currency',
      issues: [],
    },
    {
      id: 'k2',
      name: 'Broken KPI',
      description: null,
      calculation_type: 'ratio',
      configuration: {
        type: 'aggregation',
        value: { field: { kind: 'column', id: 'c2' }, aggregation: 'sum' },
      },
      format_type: 'number',
      issues: ['Field Cost no longer exists.'],
    },
  ]
  const plan: DashboardPlan = {
    name: 'My dash',
    description: '',
    worksheet_id: 'ws1',
    layout_preset: 'standard',
    warnings: ['Plan note: 1 measure selected.'],
    pages: [
      {
        name: 'Overview',
        description: '',
        widgets: [
          {
            reason: 'Bars compare categories.',
            body: {
              title: 'Sum of Sales by Region',
              visualization_type: 'bar',
              source_worksheet_id: 'ws1',
              source_definition: {
                type: 'aggregation',
                measures: [{ field: { kind: 'column', id: 'c2' }, aggregation: 'sum' }],
                dimension: { kind: 'column', id: 'c1' },
                sort_by: 'key',
                sort_dir: 'asc',
                limit: 20,
              },
            },
          },
        ],
      },
    ],
  }
  const preview: WidgetResult = {
    widget_id: 'p',
    title: 'Sum of Sales by Region',
    visualization_type: 'bar',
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
    scatter: null,
    table: null,
    calculations: [],
    warnings: [],
    dashboard_filter: null,
    calculated_at: NOW,
    chart: {
      dimension_id: 'c1',
      dimension_name: 'Region',
      dimension_type: 'text',
      date_grain: null,
      categories: ['East', 'North'],
      series: [{ name: 'Sum of Sales', values: ['400', '300'], displays: ['400', '300'] }],
      shown_categories: 2,
      total_categories: 2,
      truncated: false,
      filterable: true,
    },
  }
  const state = {
    recommend: recommend(['bar', 'horizontal_bar', 'table'], 'bar'),
    generateError: null as string | null,
    generated: 0,
  }
  backend.routes.push(
    { method: 'GET', pattern: /^\/worksheets\/ws1\/fields$/, handle: () => backend.json(catalog) },
    {
      method: 'GET',
      pattern: /^\/worksheets\/ws1\/kpis$/,
      handle: () => backend.json({ items: kpis, total: kpis.length, page: 1, page_size: 100 }),
    },
    { method: 'POST', pattern: /^\/dashboards\/plan$/, handle: () => backend.json(plan) },
    {
      method: 'POST',
      pattern: /^\/dashboards\/recommendations$/,
      handle: () => backend.json(state.recommend),
    },
    {
      method: 'POST',
      pattern: /^\/dashboards\/widget-preview$/,
      handle: () => backend.json(preview),
    },
    {
      method: 'POST',
      pattern: /^\/dashboards\/generate$/,
      handle: () => {
        state.generated++
        if (state.generateError)
          return backend.json(
            { error: { code: 'invalid_widget', message: state.generateError } },
            422,
          )
        return backend.json(
          {
            id: 'newd',
            name: 'My dash',
            project_id: p.id,
            project_name: 'Sales',
            description: '',
            status: 'draft',
            page_count: 1,
            widget_count: 2,
            created_at: NOW,
            updated_at: NOW,
            last_refreshed_at: null,
            config_version: 1,
            last_generated_at: NOW,
            generation_config: null,
            pages: [],
          },
          201,
        )
      },
    },
    {
      method: 'GET',
      pattern: /^\/dashboards\/newd$/,
      handle: () =>
        backend.json({
          id: 'newd',
          name: 'My dash',
          project_id: p.id,
          project_name: 'Sales',
          description: '',
          status: 'draft',
          page_count: 0,
          widget_count: 0,
          created_at: NOW,
          updated_at: NOW,
          last_refreshed_at: null,
          config_version: 1,
          last_generated_at: NOW,
          generation_config: null,
          pages: [],
        }),
    },
  )
  return { p, state }
}

async function fillStep1(user: ReturnType<typeof userEvent.setup>, preselected = false) {
  await user.type(await screen.findByLabelText('Dashboard name'), 'My dash')
  if (!preselected) await user.selectOptions(await screen.findByLabelText('Project'), 'Sales')
  await waitFor(() =>
    expect(
      within(screen.getByLabelText('Data source')).getByText('orders.xlsx'),
    ).toBeInTheDocument(),
  )
  await user.selectOptions(screen.getByLabelText('Data source'), 'orders.xlsx')
  await waitFor(() =>
    expect(within(screen.getByLabelText('Worksheet')).getByText(/Orders/)).toBeInTheDocument(),
  )
  await user.selectOptions(
    screen.getByLabelText('Worksheet'),
    screen.getByRole('option', { name: /Orders/ }),
  )
}
const next = (user: ReturnType<typeof userEvent.setup>) =>
  user.click(screen.getByRole('button', { name: /Next/ }))

describe('Dashboard creation wizard', () => {
  it('cannot continue until name, project, data source and worksheet are chosen', async () => {
    const user = userEvent.setup()
    setup()
    renderApp('/dashboards/new')
    expect(await screen.findByRole('button', { name: /Next/ })).toBeDisabled()
    await fillStep1(user)
    expect(screen.getByRole('button', { name: /Next/ })).toBeEnabled()
  })

  it('does not request worksheet resources before a worksheet is chosen', async () => {
    setup()
    renderApp('/dashboards/new')
    await screen.findByLabelText('Dashboard name')
    expect(backend.requests.filter((r) => r.includes('/worksheets//'))).toEqual([])
    expect(backend.notFoundPaths).toEqual([])
  })

  it('preselects the project from the project route', async () => {
    const user = userEvent.setup()
    const { p } = setup()
    renderApp(`/projects/${p.id}/dashboards/new`)
    await waitFor(() => expect(screen.getByLabelText('Project')).toHaveValue(p.id))
    await fillStep1(user, true)
    expect(screen.getByRole('button', { name: /Next/ })).toBeEnabled()
  })

  it('shows KPIs with worksheet, type, format and their warnings; broken KPIs cannot be selected', async () => {
    const user = userEvent.setup()
    setup()
    renderApp('/dashboards/new')
    await fillStep1(user)
    await next(user)
    const good = (await screen.findByLabelText('Total Sales')).closest('li') as HTMLElement
    expect(within(good).getByText('Orders · aggregation · currency')).toBeInTheDocument()
    expect(screen.getByLabelText('Broken KPI')).toBeDisabled()
    expect(screen.getByText('Field Cost no longer exists.')).toBeInTheDocument()
  })

  it('shows source warnings such as truncation', async () => {
    const user = userEvent.setup()
    setup({ catalogWarnings: ['Only the first 100000 rows were read.'] })
    renderApp('/dashboards/new')
    await fillStep1(user)
    await next(user)
    expect(await screen.findByText('Only the first 100000 rows were read.')).toBeInTheDocument()
  })

  it('walks all steps, explains recommendations, previews real values and generates', async () => {
    const user = userEvent.setup()
    const { state } = setup()
    renderApp('/dashboards/new')
    await fillStep1(user)
    await next(user)
    await user.click(await screen.findByLabelText('Total Sales'))
    await next(user)
    await user.click(await screen.findByLabelText('Region'))
    await next(user)
    await user.click(await screen.findByLabelText(/^Sales/))
    expect(screen.getByRole('combobox', { name: 'Aggregation for Sales' })).toHaveValue('sum')
    await next(user)
    // recommendations
    const card = await screen.findByTestId('chart-card')
    expect(within(card).getByText('Sum of Sales by Region')).toBeInTheDocument()
    expect(within(card).getByText('Recommended')).toBeInTheDocument()
    expect(await within(card).findByText('bar suits this data.')).toBeInTheDocument()
    expect(await within(card).findByTestId('viz-preview')).toBeInTheDocument()
    await waitFor(() =>
      expect(within(card).getByLabelText('Bar chart: Sum of Sales by Region')).toBeInTheDocument(),
    )
    expect(screen.getByText(/Plan note/)).toBeInTheDocument()
    // incompatible types are disabled with the reason available
    const line = within(card).getByRole('radio', { name: /Line chart/ })
    expect(line).toBeDisabled()
    expect(line.closest('label')).toHaveAttribute(
      'title',
      expect.stringMatching(/no natural order/),
    )
    // a valid alternative can be chosen
    await user.click(within(card).getByRole('radio', { name: /Horizontal bar chart/ }))
    expect(await within(card).findByText('horizontal_bar suits this data.')).toBeInTheDocument()
    await next(user)
    expect(screen.getByText('Sum of Sales by Region — Horizontal bar chart')).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Generate dashboard' }))
    await waitFor(() => expect(state.generated).toBe(1))
    const body = backend.bodies.find((b) => b.path === '/dashboards/generate')!.body as {
      kpi_ids: string[]
      dimensions: unknown[]
      measures: unknown[]
      charts: { visualization: string }[]
      worksheet_id: string
    }
    expect(body.kpi_ids).toEqual(['k1'])
    expect(body.dimensions).toEqual([{ kind: 'column', id: 'c1' }])
    expect(body.measures).toEqual([{ field: { kind: 'column', id: 'c2' }, aggregation: 'sum' }])
    expect(body.charts.map((c) => c.visualization)).toEqual(['horizontal_bar'])
    // navigates to the viewer
    expect(await screen.findByText('Dashboard not found').catch(() => null)).toBeNull()
    await waitFor(() => expect(backend.requests).toContain('GET /dashboards/newd'))
  })

  it('removing every chart and KPI blocks generation', async () => {
    const user = userEvent.setup()
    setup()
    renderApp('/dashboards/new')
    await fillStep1(user)
    await next(user)
    await next(user)
    await next(user)
    await next(user)
    await user.click(await screen.findByRole('button', { name: 'Remove Sum of Sales by Region' }))
    await next(user)
    expect(
      screen.getByText('Select at least one KPI or keep at least one chart.'),
    ).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Generate dashboard' })).toBeDisabled()
  })

  it('shows the server error and stays on the wizard when generation fails', async () => {
    const user = userEvent.setup()
    const { state } = setup()
    state.generateError = 'Chart 1: Region has no values.'
    renderApp('/dashboards/new')
    await fillStep1(user)
    await next(user)
    await next(user)
    await next(user)
    await next(user)
    await screen.findByTestId('chart-card')
    await next(user)
    await user.click(screen.getByRole('button', { name: 'Generate dashboard' }))
    expect(await screen.findByText('Chart 1: Region has no values.')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Generate dashboard' })).toBeEnabled()
  })

  it('goes back without losing choices', async () => {
    const user = userEvent.setup()
    setup()
    renderApp('/dashboards/new')
    await fillStep1(user)
    await next(user)
    await user.click(await screen.findByLabelText('Total Sales'))
    await user.click(screen.getByRole('button', { name: /Back/ }))
    expect(screen.getByLabelText('Dashboard name')).toHaveValue('My dash')
    await next(user)
    expect(await screen.findByLabelText('Total Sales')).toBeChecked()
  })
})
