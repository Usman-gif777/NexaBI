import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import type {
  CatalogField,
  FieldCatalog,
  KPI,
  KPITemplate,
  Measure,
} from '@/features/calculations/types'
import type { Worksheet } from '@/features/worksheets/types'
import { FakeBackend, renderApp } from '@/test/fake-backend'

let backend: FakeBackend
beforeEach(() => {
  backend = new FakeBackend()
  backend.install()
})
afterEach(() => vi.unstubAllGlobals())

const field = (
  id: string,
  name: string,
  type: string,
  over: Partial<CatalogField> = {},
): CatalogField => {
  const numeric = ['integer', 'decimal', 'currency'].includes(type)
  return {
    id,
    name,
    column_reference: id,
    data_type: type,
    suggested_role: numeric ? 'measure' : 'dimension',
    suggestion_reasons: [numeric ? 'Numeric values are usually measured.' : 'Text categories.'],
    role: numeric ? 'measure' : 'dimension',
    role_source: 'suggested',
    allowed_roles: numeric ? ['dimension', 'measure'] : [],
    usable: true,
    notes: [],
    missing_count: 0,
    distinct_count: 3,
    value_unit: null,
    filter_operators: numeric
      ? ['equals', 'gt', 'between', 'is_empty']
      : type === 'date'
        ? ['before', 'after', 'between']
        : ['equals', 'contains', 'is_empty'],
    aggregations: numeric
      ? ['sum', 'avg', 'min', 'max', 'median', 'count_non_empty', 'count_distinct']
      : type === 'date'
        ? ['min', 'max', 'count_non_empty', 'count_distinct']
        : ['count_non_empty', 'count_distinct'],
    ...over,
  }
}

const trace = {
  engine_version: '1.0',
  calculated_at: '2026-11-26T00:00:00Z',
  worksheet_name: 'Orders',
  data_source_filename: 'orders.xlsx',
  formula: 'SUM(Sales)',
  source_fields: [{ id: 'f2', name: 'Sales', type: 'decimal' }],
  filters: { count: 0, description: null },
  rounding: 'Half-up to 6 decimal places',
}
const counts = {
  total_records: 5,
  records_in_scope: 5,
  filtered_out: 0,
  records_with_value: 5,
  records_excluded: 0,
}

interface State {
  catalog: FieldCatalog
  measures: Measure[]
  kpis: KPI[]
}

const TEMPLATES: KPITemplate[] = [
  {
    id: 'profit_margin',
    name: 'Profit margin',
    category: 'ratio',
    description: 'Profit divided by revenue.',
    calculation_type: 'ratio',
    format_type: 'percentage',
    multiplier: 100,
    slots: [
      { slot: 'numerator', label: 'Profit field', accepts: 'any', default_aggregation: 'sum' },
      { slot: 'denominator', label: 'Revenue field', accepts: 'any', default_aggregation: 'sum' },
    ],
    notes: '',
  },
]

function setup(over: Partial<Worksheet> = {}, catalogOver: Partial<FieldCatalog> = {}): State {
  const p = backend.addProject()
  const ds = backend.addDataSource(p, { original_filename: 'orders.xlsx' })
  const ws: Worksheet = {
    id: 'w1',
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
    updated_at: '2026-02-01T00:00:00Z',
    ...over,
  }
  backend.worksheets = [ws]
  const st: State = {
    catalog: {
      worksheet_id: 'w1',
      worksheet_name: 'Orders',
      data_source_filename: 'orders.xlsx',
      status: ws.status,
      is_truncated: false,
      total_rows: 5,
      warnings: [],
      fields: [
        field('f1', 'Region', 'text'),
        field('f2', 'Sales', 'decimal'),
        field('f3', 'Cost', 'decimal', { missing_count: 1 }),
        field('f4', 'Order Date', 'date'),
      ],
      measures: [],
      ...catalogOver,
    },
    measures: [],
    kpis: [],
  }
  const ok = (b: unknown, s = 200) => backend.json(b, s)
  backend.routes.push(
    {
      method: 'GET',
      pattern: /^\/worksheets\/w1\/fields$/,
      handle: () => ok({ ...st.catalog, measures: st.measures }),
    },
    {
      method: 'PATCH',
      pattern: /^\/worksheets\/w1\/fields\/(f\d)\/role$/,
      handle: (m, body) => {
        const f = st.catalog.fields.find((x) => x.id === m[1])!
        const role = (body as { role: 'dimension' | 'measure' | null }).role
        f.role = role ?? f.suggested_role
        f.role_source = role ? 'user' : 'suggested'
        return ok(f)
      },
    },
    { method: 'GET', pattern: /^\/kpi-templates$/, handle: () => ok(TEMPLATES) },
    {
      method: 'GET',
      pattern: /^\/worksheets\/w1\/kpis$/,
      handle: () => ok({ items: st.kpis, total: st.kpis.length, page: 1, page_size: 100 }),
    },
    {
      method: 'POST',
      pattern: /^\/worksheets\/w1\/measures\/validate$/,
      handle: (_m, body) => {
        const e = (body as { expression: string }).expression
        return ok(
          e.includes('[Nope]')
            ? { valid: false, errors: ['Unknown field or measure [Nope].'] }
            : { valid: true, errors: [] },
        )
      },
    },
    {
      method: 'POST',
      pattern: /^\/worksheets\/w1\/measures\/preview$/,
      handle: () =>
        ok({
          validation: { valid: true, errors: [] },
          sample_rows: [
            { row_number: 2, inputs: { Sales: '100', Cost: '60' }, result: '40', note: null },
          ],
          rows_evaluated: 5,
          rows_with_result: 4,
          rows_null_result: 1,
          rows_division_by_zero: 0,
          warnings: [],
        }),
    },
    {
      method: 'POST',
      pattern: /^\/worksheets\/w1\/measures$/,
      handle: (_m, body) => {
        const b = body as Pick<Measure, 'name' | 'expression' | 'format_type'>
        if (st.measures.some((x) => x.name.toLowerCase() === b.name.toLowerCase()))
          return ok(
            {
              error: {
                code: 'invalid_measure',
                message: `A measure named '${b.name}' already exists in this worksheet.`,
              },
            },
            422,
          )
        const m: Measure = {
          id: `m${st.measures.length + 1}`,
          worksheet_id: 'w1',
          description: null,
          issues: [],
          ...b,
        }
        st.measures.push(m)
        return ok(m, 201)
      },
    },
    {
      method: 'DELETE',
      pattern: /^\/measures\/(m\d+)$/,
      handle: (m) => {
        st.measures = st.measures.filter((x) => x.id !== m[1])
        return backend.json(null, 204)
      },
    },
    {
      method: 'POST',
      pattern: /^\/worksheets\/w1\/aggregate$/,
      handle: (_m, body) => {
        const b = body as { aggregation: string; filters?: unknown; field?: { id: string } }
        if (b.aggregation === 'sum' && b.field?.id === 'f1')
          return ok(
            { error: { code: 'unsupported_field', message: 'SUM needs a numeric field.' } },
            422,
          )
        return ok({
          operation: b.aggregation,
          value: '1000',
          display: '1,000.00',
          status: 'ok',
          counts: b.filters ? { ...counts, filtered_out: 3, records_in_scope: 2 } : counts,
          groups: null,
          total_groups: null,
          groups_truncated: false,
          warnings: [{ code: 'x', message: 'One row was excluded because it is empty.' }],
          trace: {
            ...trace,
            filters: b.filters ? { count: 1, description: 'Region equals North' } : trace.filters,
          },
        })
      },
    },
    {
      method: 'POST',
      pattern: /^\/worksheets\/w1\/kpis\/preview$/,
      handle: () =>
        ok({
          name: null,
          calculation_type: 'ratio',
          value: '43',
          display: '43.00%',
          status: 'ok',
          message: null,
          numerator: '430',
          denominator: '1000',
          formula: 'SUM(Cost) / SUM(Sales) × 100',
          counts,
          comparison: null,
          warnings: [],
          trace,
        }),
    },
    {
      method: 'POST',
      pattern: /^\/worksheets\/w1\/kpis$/,
      handle: (_m, body) => {
        const b = body as Pick<KPI, 'name' | 'format_type' | 'configuration'>
        const k: KPI = {
          id: `k${st.kpis.length + 1}`,
          description: null,
          calculation_type: b.configuration.type,
          issues: [],
          ...b,
        }
        st.kpis.push(k)
        return ok(k, 201)
      },
    },
  )
  return st
}

const open = async () => {
  renderApp('/calculations/w1')
  await screen.findByRole('tab', { name: /Field catalog/ })
}

describe('Calculation Workspace', () => {
  it('shows a loading state, then the field catalog with suggested roles', async () => {
    setup()
    renderApp('/calculations/w1')
    expect(await screen.findByLabelText('Loading calculation workspace')).toBeInTheDocument()
    const table = await screen.findByRole('table')
    expect(within(table).getByText('Region')).toBeInTheDocument()
    expect(within(table).getByText('Sales')).toBeInTheDocument()
    expect(screen.getByLabelText('Role for Sales')).toHaveDisplayValue('Measure (suggested)')
    expect(
      screen.getByText(
        'Roles are suggestions from detected types and profiles, never from column names.',
        { exact: false },
      ),
    ).toBeInTheDocument()
    expect(screen.getAllByText('Dimension').length).toBeGreaterThan(0)
  })

  it('lets the user override a role and marks it as changed', async () => {
    setup()
    await open()
    await userEvent.selectOptions(await screen.findByLabelText('Role for Sales'), 'dimension')
    await waitFor(() =>
      expect(backend.bodies.find((b) => b.method === 'PATCH')?.body).toEqual({ role: 'dimension' }),
    )
    expect(await screen.findByText('Changed')).toBeInTheDocument()
  })

  it('shows an error state with retry when the catalog fails', async () => {
    setup()
    backend.routes.unshift({
      method: 'GET',
      pattern: /^\/worksheets\/w1\/fields$/,
      handle: () =>
        backend.json(
          { error: { code: 'conflict', message: 'The stored file changed. Reprocess first.' } },
          409,
        ),
    })
    renderApp('/calculations/w1')
    expect(await screen.findByText('The stored file changed. Reprocess first.')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Try again' })).toBeInTheDocument()
  })

  it('shows an empty state for a worksheet without data', async () => {
    setup({ status: 'empty' }, { status: 'empty' })
    renderApp('/calculations/w1')
    expect(
      await screen.findByText('This worksheet has no data to calculate on'),
    ).toBeInTheDocument()
    expect(screen.queryByRole('tab')).not.toBeInTheDocument()
  })

  it('shows worksheet warnings such as truncation', async () => {
    setup({}, { warnings: ['Only the first 200,000 rows were read.'] })
    await open()
    expect(await screen.findByText('Only the first 200,000 rows were read.')).toBeInTheDocument()
  })

  it('builds an aggregation with a filter, runs it and shows counts, warnings and traceability', async () => {
    setup()
    await open()
    await userEvent.click(screen.getByRole('tab', { name: 'Aggregation' }))
    const run = screen.getByRole('button', { name: /Run aggregation/ })
    expect(run).toBeDisabled()
    await userEvent.selectOptions(screen.getByLabelText('Field to aggregate'), 'column:f2')
    await userEvent.selectOptions(screen.getByRole('combobox', { name: 'Aggregation' }), 'sum')
    await userEvent.click(screen.getByRole('button', { name: /Add filter/ }))
    await userEvent.selectOptions(screen.getByLabelText('Filter 1 field'), 'column:f1')
    await userEvent.selectOptions(screen.getByLabelText('Filter 1 operator'), 'equals')
    await userEvent.type(screen.getByLabelText('Filter 1 value'), 'North')
    await userEvent.click(run)
    expect(await screen.findByTestId('result-value')).toHaveTextContent('1,000.00')
    const post = backend.bodies.find((b) => b.path.endsWith('/aggregate'))!.body as Record<
      string,
      unknown
    >
    expect(post).toMatchObject({
      aggregation: 'sum',
      field: { kind: 'column', id: 'f2' },
      filters: {
        logic: 'and',
        conditions: [{ field: { kind: 'column', id: 'f1' }, operator: 'equals', value: 'North' }],
      },
    })
    expect(screen.getByText('Filtered out')).toBeInTheDocument()
    expect(screen.getByText('One row was excluded because it is empty.')).toBeInTheDocument()
    await userEvent.click(screen.getByText('How this was calculated'))
    expect(screen.getByText('Region equals North')).toBeInTheDocument()
    expect(screen.getByText('SUM(Sales)')).toBeInTheDocument()
  })

  it('offers only the filter operators valid for the selected field type', async () => {
    setup()
    await open()
    await userEvent.click(screen.getByRole('tab', { name: 'Aggregation' }))
    await userEvent.click(screen.getByRole('button', { name: /Add filter/ }))
    await userEvent.selectOptions(screen.getByLabelText('Filter 1 field'), 'column:f4')
    const ops = within(screen.getByLabelText('Filter 1 operator'))
      .getAllByRole('option')
      .map((o) => o.textContent)
    expect(ops).toEqual(['Operator…', 'before', 'after', 'between'])
  })

  it('offers only aggregations valid for the field type (no SUM on text)', async () => {
    setup()
    await open()
    await userEvent.click(screen.getByRole('tab', { name: 'Aggregation' }))
    await userEvent.selectOptions(screen.getByLabelText('Field to aggregate'), 'column:f1')
    expect(
      within(screen.getByRole('combobox', { name: 'Aggregation' })).queryByRole('option', {
        name: 'Sum',
      }),
    ).not.toBeInTheDocument()
  })

  it('shows the engine error in the results panel when a calculation fails', async () => {
    setup()
    backend.routes.unshift({
      method: 'POST',
      pattern: /^\/worksheets\/w1\/aggregate$/,
      handle: () =>
        backend.json(
          {
            error: {
              code: 'calculation_timeout',
              message: 'The calculation exceeded the time limit.',
            },
          },
          504,
        ),
    })
    await open()
    await userEvent.click(screen.getByRole('tab', { name: 'Aggregation' }))
    await userEvent.selectOptions(screen.getByLabelText('Field to aggregate'), 'column:f2')
    await userEvent.selectOptions(screen.getByRole('combobox', { name: 'Aggregation' }), 'sum')
    await userEvent.click(screen.getByRole('button', { name: /Run aggregation/ }))
    expect(await screen.findByText('Calculation failed')).toBeInTheDocument()
    expect(screen.getByText('The calculation exceeded the time limit.')).toBeInTheDocument()
  })

  it('validates an expression, previews it and saves a measure', async () => {
    const st = setup()
    await open()
    await userEvent.click(screen.getByRole('tab', { name: 'Measures' }))
    await userEvent.click(screen.getByLabelText('Expression'))
    await userEvent.paste('[Nope] + 1')
    await userEvent.click(screen.getByRole('button', { name: /Validate/ }))
    expect(await screen.findByText('Unknown field or measure [Nope].')).toBeInTheDocument()
    await userEvent.clear(screen.getByLabelText('Expression'))
    await userEvent.click(screen.getByLabelText('Expression'))
    await userEvent.paste('[Sales] - [Cost]')
    await userEvent.click(screen.getByRole('button', { name: /Validate/ }))
    expect(await screen.findByText('Expression is valid.')).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: /Preview/ }))
    const preview = await screen.findByLabelText('Measure preview')
    expect(within(preview).getByText(/5 rows evaluated/)).toHaveTextContent('1 empty')
    expect(within(preview).getByText('Sales: 100 · Cost: 60')).toBeInTheDocument()
    await userEvent.type(screen.getByLabelText('Measure name'), 'Margin')
    await userEvent.click(screen.getByRole('button', { name: /Save measure/ }))
    expect(await screen.findByText('Margin')).toBeInTheDocument()
    expect(st.measures).toHaveLength(1)
    // duplicate name is rejected by the backend and the message is shown
    await userEvent.click(screen.getByLabelText('Expression'))
    await userEvent.paste('[Sales]')
    await userEvent.type(screen.getByLabelText('Measure name'), 'margin')
    await userEvent.click(screen.getByRole('button', { name: /Save measure/ }))
    expect(await screen.findByText(/already exists in this worksheet/)).toBeInTheDocument()
  })

  it('deletes a measure only after confirmation', async () => {
    const st = setup()
    st.measures.push({
      id: 'm1',
      worksheet_id: 'w1',
      name: 'Margin',
      description: null,
      expression: '[Sales] - [Cost]',
      format_type: 'number',
      issues: [],
    })
    await open()
    await userEvent.click(screen.getByRole('tab', { name: 'Measures' }))
    await userEvent.click(await screen.findByRole('button', { name: 'Delete Margin' }))
    expect(st.measures).toHaveLength(1)
    await userEvent.click(
      within(await screen.findByRole('alertdialog')).getByRole('button', { name: 'Delete' }),
    )
    await waitFor(() => expect(st.measures).toHaveLength(0))
  })

  it('creates a ratio KPI from a template without auto-selecting any field', async () => {
    const st = setup()
    await open()
    await userEvent.click(screen.getByRole('tab', { name: 'KPIs' }))
    await userEvent.click(await screen.findByRole('button', { name: 'Profit margin' }))
    expect(screen.getByLabelText('KPI name')).toHaveValue('Profit margin')
    expect(screen.getByLabelText('Numerator field')).toHaveValue('')
    expect(screen.getByLabelText('Denominator field')).toHaveValue('')
    const previewBtn = screen.getByRole('button', { name: /Preview KPI/ })
    expect(previewBtn).toBeDisabled()
    await userEvent.selectOptions(screen.getByLabelText('Numerator field'), 'column:f3')
    await userEvent.selectOptions(screen.getByLabelText('Denominator field'), 'column:f2')
    expect(screen.getByLabelText('Numerator aggregation')).toHaveValue('')
    await userEvent.selectOptions(screen.getByLabelText('Numerator aggregation'), 'sum')
    await userEvent.selectOptions(screen.getByLabelText('Denominator aggregation'), 'sum')
    await userEvent.click(previewBtn)
    expect(await screen.findByTestId('result-value')).toHaveTextContent('43.00%')
    expect(screen.getByText(/Numerator 430/)).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: /Save KPI/ }))
    await waitFor(() => expect(st.kpis).toHaveLength(1))
    expect(st.kpis[0]!.configuration).toMatchObject({ type: 'ratio', multiplier: 100 })
    expect(await screen.findByText('Profit margin', { selector: 'p' })).toBeInTheDocument()
  })
})

const RAW = import.meta.glob('/src/features/calculations/*.tsx', {
  query: '?raw',
  import: 'default',
  eager: true,
}) as Record<string, string>
const PAGE = Object.values(
  import.meta.glob('/src/pages/calculation-workspace-page.tsx', {
    query: '?raw',
    import: 'default',
    eager: true,
  }) as Record<string, string>,
)[0]!

describe('theming and responsiveness (static checks)', () => {
  it('uses only theme tokens for colour (no hard-coded colours that break light/dark)', () => {
    for (const [name, src] of Object.entries(RAW)) {
      expect(src, name).not.toMatch(
        /#[0-9a-fA-F]{3,8}\b|\b(?:bg|text|border)-(?:white|black|gray|slate|zinc|red|green|blue)-?\d*\b/,
      )
    }
  })

  it('renders under the dark theme class', async () => {
    document.documentElement.classList.add('dark')
    setup()
    await open()
    expect(screen.getByRole('table')).toBeInTheDocument()
    document.documentElement.classList.remove('dark')
  })

  it('has responsive grid breakpoints on the workspace and builders', () => {
    expect(PAGE).toMatch(/xl:grid-cols/)
    const fb = Object.entries(RAW).find(([n]) => n.endsWith('filter-builder.tsx'))![1]
    expect(fb).toMatch(/sm:grid-cols/)
  })
})
