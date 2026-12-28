import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import type { DataSource } from '@/features/data-sources/types'
import type { Worksheet, WorksheetColumn } from '@/features/worksheets/types'
import { FakeBackend, renderApp } from '@/test/fake-backend'

let backend: FakeBackend
beforeEach(() => {
  backend = new FakeBackend()
  backend.install()
})
afterEach(() => vi.unstubAllGlobals())

const col = (
  i: number,
  name: string,
  type: string,
  extra: Partial<WorksheetColumn> = {},
): WorksheetColumn => ({
  id: `c${i}`,
  position: i,
  column_reference: String.fromCharCode(64 + i),
  original_name: name,
  display_name: name,
  is_blank_header: false,
  is_duplicate_header: false,
  inferred_type: type,
  physical_type: type,
  semantic_type: null,
  type_confidence: 1,
  ...extra,
})

const COLUMNS = [
  col(1, 'Region', 'text'),
  col(2, 'Units', 'integer'),
  col(3, 'Unnamed (C)', 'mixed', { original_name: null, is_blank_header: true }),
]

function sheet(ds: DataSource, over: Partial<Worksheet> = {}): Worksheet {
  return {
    id: crypto.randomUUID(),
    data_source_id: ds.id,
    name: 'Sales',
    position: 0,
    is_hidden: false,
    is_selected: true,
    status: 'processed',
    error_message: null,
    detected_header_row: 4,
    header_row: 4,
    header_source: 'detected',
    header_confidence: 0.9,
    needs_header_confirmation: false,
    total_rows: 120,
    total_columns: 3,
    is_truncated: false,
    updated_at: '2026-02-01T00:00:00Z',
    ...over,
  }
}

function setup(sheets: Partial<Worksheet>[] = [{}], dsOver: Partial<DataSource> = {}) {
  const p = backend.addProject()
  const ds = backend.addDataSource(p, { original_filename: 'book.xlsx', ...dsOver })
  backend.worksheets = sheets.map((o, i) => sheet(ds, { position: i, name: `Sheet${i + 1}`, ...o }))
  const first = backend.worksheets[0]!
  backend.derived.columns = COLUMNS
  backend.derived.preview = (url: URL) => {
    const page = Number(url.searchParams.get('page') ?? 1)
    const size = Number(url.searchParams.get('page_size') ?? 50)
    const search = url.searchParams.get('search')
    const total = search ? 1 : 120
    const rows = Array.from(
      { length: Math.min(size, Math.max(0, total - (page - 1) * size)) },
      (_, i) => ({
        row_number: 5 + (page - 1) * size + i,
        values: search ? ['Match', 1, null] : [`R${(page - 1) * size + i}`, i, null],
      }),
    )
    return new Response(
      JSON.stringify({
        worksheet_id: first.id,
        columns: COLUMNS,
        rows,
        page,
        page_size: size,
        total_rows: total,
        total_pages: Math.ceil(total / size),
        search,
        is_truncated: false,
      }),
    )
  }
  backend.derived['header-detection'] = {
    worksheet_id: first.id,
    detected_header_row: 4,
    header_row: 4,
    source: 'detected',
    confidence: 0.9,
    needs_confirmation: false,
    candidates: [
      { row: 4, score: 0.9, preview: ['Region', 'Units'], reasons: ['cells are text labels'] },
      {
        row: 1,
        score: 0.3,
        preview: ['Quarterly Report'],
        reasons: ['single cell above a wider table (looks like a title)'],
      },
      { row: 0, score: 0.1, preview: ['Quarterly Report'], reasons: ['treat all rows as data'] },
    ],
  }
  backend.derived.profile = {
    worksheet_id: first.id,
    total_rows: 120,
    total_columns: 3,
    empty_rows: 0,
    empty_columns: 1,
    non_empty_cells: 240,
    missing_cells: 120,
    duplicate_rows: 2,
    completeness_pct: 66.7,
    formula_cells: 3,
    uncached_formula_cells: 3,
    error_cells: 0,
    is_truncated: false,
    profiled_at: '2026-02-01T00:00:00Z',
    profile_version: 1,
    quality_indicators: [
      {
        code: 'uncached_formulas',
        severity: 'warning',
        message: '3 formula cell(s) have no stored result.',
        count: 3,
        columns: [],
      },
    ],
    columns: [
      {
        column_id: 'c2',
        display_name: 'Units',
        inferred_type: 'integer',
        non_empty_count: 120,
        empty_count: 0,
        null_pct: 0,
        distinct_count: 100,
        unique_pct: 83.3,
        duplicate_values: 20,
        min_value: 1,
        max_value: 99,
        mean_value: 50,
        median_value: 49,
        sum_value: 6000,
        earliest: null,
        latest: null,
        sample_values: [1, 2],
        additional_statistics: {},
      },
    ],
  }
  backend.derived.columnProfile = {
    ...(backend.derived.profile as { columns: object[] }).columns[0],
  }
  return { p, ds, first }
}

describe('Data Explorer', () => {
  it('auto-processes an uploaded file once, then shows worksheets and a real preview', async () => {
    const { ds } = setup([
      { name: 'Sales' },
      { name: 'Secret', is_hidden: true, is_selected: false },
    ])
    renderApp(`/data-sources/${ds.id}`)
    expect(await screen.findByRole('heading', { name: 'Sales' })).toBeInTheDocument()
    expect(backend.processCalls).toBe(1)
    const nav = screen.getByRole('navigation', { name: 'Worksheets' })
    expect(within(nav).getByText('Secret')).toBeInTheDocument()
    expect(within(nav).getByText('Hidden')).toBeInTheDocument()
    expect(await screen.findByText('R0')).toBeInTheDocument()
    expect(screen.getByText('Rows 1–50 of 120')).toBeInTheDocument()
    expect(screen.getByText('Header is on row 4 (detected).')).toBeInTheDocument()
  })

  it('does not re-process an already processed file', async () => {
    const { ds } = setup([{}], { status: 'processed', worksheet_count: 1 })
    renderApp(`/data-sources/${ds.id}`)
    expect(await screen.findByText('R0')).toBeInTheDocument()
    expect(backend.processCalls).toBe(0)
  })

  it('paginates and searches the preview via the API', async () => {
    const user = userEvent.setup()
    const { ds } = setup([{}], { status: 'processed', worksheet_count: 1 })
    renderApp(`/data-sources/${ds.id}`)
    await screen.findByText('R0')
    await user.click(screen.getByRole('button', { name: /Next/ }))
    expect(await screen.findByText('R50')).toBeInTheDocument()
    expect(screen.getByText('Page 2 of 3')).toBeInTheDocument()
    await user.type(screen.getByLabelText('Search rows'), 'zzz')
    expect(await screen.findByText('Match')).toBeInTheDocument()
    expect(backend.requests.some((r) => r.includes('search=zzz'))).toBe(true)
  })

  it('keeps the page chosen right after load (debounce must not reset paging)', async () => {
    const user = userEvent.setup()
    const { ds } = setup([{}], { status: 'processed', worksheet_count: 1 })
    renderApp(`/data-sources/${ds.id}`)
    await screen.findByText('R0')
    await user.click(screen.getByRole('button', { name: /Next/ }))
    await new Promise((r) => setTimeout(r, 500))
    expect(await screen.findByText('Page 2 of 3')).toBeInTheDocument()
  })

  it('shows columns with blank-header flags and the profile with quality observations', async () => {
    const user = userEvent.setup()
    const { ds } = setup([{}], { status: 'processed', worksheet_count: 1 })
    renderApp(`/data-sources/${ds.id}`)
    await user.click(await screen.findByRole('tab', { name: 'Columns' }))
    expect(await screen.findByText('Blank header')).toBeInTheDocument()
    expect(screen.getByText('(blank)')).toBeInTheDocument()
    await user.click(screen.getByRole('tab', { name: 'Profile' }))
    expect(await screen.findByText(/3 formula cell\(s\) have no stored result/)).toBeInTheDocument()
    expect(screen.getByText('66.7%')).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Units' }))
    const dialog = await screen.findByRole('dialog')
    expect(await within(dialog).findByText('6,000')).toBeInTheDocument()
  })

  it('asks for header confirmation and lets the user choose another row', async () => {
    const user = userEvent.setup()
    const { ds, first } = setup([{ needs_header_confirmation: true, header_confidence: 0.55 }], {
      status: 'processed',
      worksheet_count: 1,
    })
    renderApp(`/data-sources/${ds.id}`)
    expect(await screen.findByText(/Please confirm this is correct/)).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Change header row' }))
    await user.click(await screen.findByRole('radio', { name: /^Row 1 / }))
    await user.click(screen.getByRole('button', { name: 'Apply and reprocess' }))
    await waitFor(() => expect(first.header_row).toBe(1))
    expect(first.header_source).toBe('manual')
    expect(await screen.findByText('Header row updated.')).toBeInTheDocument()
  })

  it('accepts any typed header row and shows backend validation errors', async () => {
    const user = userEvent.setup()
    const { ds, first } = setup([{}], { status: 'processed', worksheet_count: 1 })
    renderApp(`/data-sources/${ds.id}`)
    await user.click(await screen.findByRole('button', { name: 'Change header row' }))
    await user.type(screen.getByLabelText(/Or enter any row number/), '7')
    await user.click(screen.getByRole('button', { name: 'Apply and reprocess' }))
    await waitFor(() => expect(first.header_row).toBe(7))
    await user.click(screen.getByRole('button', { name: 'Change header row' }))
    await user.clear(screen.getByLabelText(/Or enter any row number/))
    await user.type(screen.getByLabelText(/Or enter any row number/), '500')
    await user.click(screen.getByRole('button', { name: 'Apply and reprocess' }))
    expect(await screen.findByText(/beyond the last row with data/)).toBeInTheDocument()
    expect(first.header_row).toBe(7)
  })

  it('toggles worksheet selection', async () => {
    const user = userEvent.setup()
    const { ds, first } = setup([{}], { status: 'processed', worksheet_count: 1 })
    renderApp(`/data-sources/${ds.id}`)
    await user.click(await screen.findByLabelText('Include Sheet1 in analysis'))
    await waitFor(() => expect(first.is_selected).toBe(false))
  })

  it('shows empty-worksheet and failed-file states honestly', async () => {
    const { ds } = setup(
      [{ status: 'empty', is_selected: false, total_rows: 0, total_columns: 0 }],
      { status: 'processed', worksheet_count: 1 },
    )
    renderApp(`/data-sources/${ds.id}`)
    expect(await screen.findByText('This worksheet is empty')).toBeInTheDocument()
  })

  it('reports a corrupted file with the backend message and a retry', async () => {
    const { ds } = setup([{}])
    backend.failProcessing.add(ds.id)
    renderApp(`/data-sources/${ds.id}`)
    expect(await screen.findByText('This file could not be processed')).toBeInTheDocument()
    expect(screen.getByText(/corrupted and could not be read/)).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Try again' })).toBeInTheDocument()
  })

  it('shows not-found for an unknown data source', async () => {
    renderApp('/data-sources/does-not-exist')
    expect(await screen.findByText('Data source not found')).toBeInTheDocument()
  })

  it('lists worksheet count, processing status and an Open action', async () => {
    const user = userEvent.setup()
    const p = backend.addProject()
    const d = backend.addDataSource(p, {
      status: 'processed',
      worksheet_count: 3,
      original_filename: 'done.xlsx',
    })
    backend.addDataSource(p, { status: 'failed', original_filename: 'bad.xlsx' })
    renderApp('/data-sources')
    const row = (await screen.findByText('done.xlsx')).closest('tr')!
    expect(within(row).getByText('Processed')).toBeInTheDocument()
    expect(within(row).getByText('3')).toBeInTheDocument()
    expect(screen.getByText('Failed')).toBeInTheDocument()
    await user.click(within(row).getByRole('link', { name: 'Open done.xlsx in Data Explorer' }))
    expect(await screen.findByRole('link', { name: /All data sources/ })).toBeInTheDocument()
    expect(d.id).toBeTruthy()
  })
})
