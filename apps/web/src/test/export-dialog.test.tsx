import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { ExportDialog } from '@/features/exports/export-dialog'
import type { ExportRecord } from '@/features/exports/types'
import type { DashboardModel } from '@/features/dashboards/types'
import { FakeBackend } from '@/test/fake-backend'

let backend: FakeBackend
beforeEach(() => {
  backend = new FakeBackend()
  backend.install()
})
afterEach(() => vi.unstubAllGlobals())

const NOW = '2026-11-28T10:00:00Z'
const dash = {
  id: 'd1',
  config_version: 4,
  pages: [
    {
      id: 'pg1',
      name: 'Overview',
      widgets: [{ id: 'w1', title: 'Total Sales' }],
    },
    { id: 'pg2', name: 'Regions', widgets: [] },
  ],
} as unknown as DashboardModel

const record = (over: Partial<ExportRecord> = {}): ExportRecord => ({
  id: 'e1',
  dashboard_id: 'd1',
  format: 'pdf',
  status: 'completed',
  filename: 'Sales-overview.pdf',
  size_bytes: 20480,
  content_type: 'application/pdf',
  dashboard_version: 4,
  scope_label: 'Whole dashboard',
  error_code: null,
  error_message: null,
  created_at: NOW,
  expires_at: '2026-11-28T11:00:00Z',
  duration_ms: 900,
  download_url: '/api/v1/exports/e1/download',
  ...over,
})

function open(dirty = false, res: () => Response = () => backend.json(record(), 201)) {
  backend.routes.push({ method: 'POST', pattern: /^\/dashboards\/d1\/export$/, handle: res })
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  render(
    <QueryClientProvider client={qc}>
      <ExportDialog dashboard={dash} activePageId="pg1" dirty={dirty} onClose={() => {}} />
    </QueryClientProvider>,
  )
}

describe('ExportDialog', () => {
  it('states that the saved version is exported and warns about unsaved changes', () => {
    open(true)
    expect(screen.getByText(/saved version \(v4\)/i)).toBeInTheDocument()
    expect(screen.getByRole('alert')).toHaveTextContent(/unsaved changes.*NOT be included/i)
  })

  it('sends the chosen options with the saved version and offers the real download', async () => {
    const user = userEvent.setup()
    open()
    await user.selectOptions(screen.getByLabelText('Orientation'), 'portrait')
    await user.selectOptions(screen.getByLabelText('Paper size'), 'letter')
    await user.selectOptions(screen.getByLabelText('Theme'), 'dark')
    await user.click(screen.getByRole('button', { name: 'Export' }))
    const link = await screen.findByRole('button', { name: /download/i })
    expect(link).toBeEnabled()
    const sent = backend.bodies.find((b) => b.path.endsWith('/export'))!.body as Record<
      string,
      unknown
    >
    expect(sent).toMatchObject({
      format: 'pdf',
      scope: 'dashboard',
      expected_version: 4,
      orientation: 'portrait',
      paper: 'letter',
      theme: 'dark',
    })
    expect(screen.getByRole('status')).toHaveTextContent(/saved version v4/i)
  })

  it('exports one page or one widget by id, and PNG sends the scale', async () => {
    const user = userEvent.setup()
    open()
    await user.selectOptions(screen.getByLabelText('Format'), 'png')
    await user.selectOptions(screen.getByLabelText('Resolution'), '3')
    await user.selectOptions(screen.getByLabelText('What to export'), 'pages')
    await user.selectOptions(screen.getByLabelText('Page'), 'pg2')
    await user.click(screen.getByRole('button', { name: 'Export' }))
    await screen.findByRole('button', { name: /download/i })
    expect(backend.bodies.at(-1)!.body).toMatchObject({
      format: 'png',
      scale: 3,
      scope: 'pages',
      page_ids: ['pg2'],
    })
  })

  it('shows the error and a Retry for a failed export, then succeeds', async () => {
    const user = userEvent.setup()
    let n = 0
    open(false, () =>
      n++ === 0
        ? backend.json(
            record({
              status: 'failed',
              download_url: null,
              error_code: 'export_render_failed',
              error_message: 'The export could not be generated.',
            }),
            201,
          )
        : backend.json(record(), 201),
    )
    await user.click(screen.getByRole('button', { name: 'Export' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('could not be generated')
    expect(screen.queryByRole('button', { name: /download/i })).toBeNull()
    await user.click(screen.getByRole('button', { name: 'Retry' }))
    expect(await screen.findByRole('button', { name: /download/i })).toBeInTheDocument()
  })

  it('shows a clear message when the saved version changed (stale)', async () => {
    const user = userEvent.setup()
    open(false, () =>
      backend.json(
        { error: { code: 'export_invalid', message: 'The dashboard changed. Reopen it.' } },
        422,
      ),
    )
    await user.click(screen.getByRole('button', { name: 'Export' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('The dashboard changed')
  })

  it('hides a finished download as soon as an option changes', async () => {
    const user = userEvent.setup()
    open()
    await user.click(screen.getByRole('button', { name: 'Export' }))
    await screen.findByRole('button', { name: /download/i })
    await user.selectOptions(screen.getByLabelText('Theme'), 'dark')
    await waitFor(() => expect(screen.queryByRole('button', { name: /download/i })).toBeNull())
    expect(screen.getByRole('button', { name: 'Export' })).toBeInTheDocument()
  })

  it('PPTX sends slide options and hides PDF-only options', async () => {
    const user = userEvent.setup()
    open()
    await user.selectOptions(screen.getByLabelText('Format'), 'pptx')
    expect(screen.queryByLabelText('Orientation')).toBeNull()
    expect(screen.getByTestId('format-note')).toHaveTextContent(/editable PowerPoint charts/i)
    await user.click(screen.getByLabelText('Summary slide'))
    await user.click(screen.getByRole('button', { name: 'Export' }))
    await screen.findByRole('button', { name: /download/i })
    expect(backend.bodies.at(-1)!.body).toMatchObject({
      format: 'pptx',
      include_title_slide: true,
      include_summary_slide: false,
    })
  })

  it('XLSX has no theme/layout and says it holds aggregates, not source records', async () => {
    const user = userEvent.setup()
    open()
    await user.selectOptions(screen.getByLabelText('Format'), 'xlsx')
    expect(screen.queryByLabelText('Theme')).toBeNull()
    expect(screen.getByTestId('format-note')).toHaveTextContent(/not the source records/i)
    await user.click(screen.getByRole('button', { name: 'Export' }))
    await screen.findByRole('button', { name: /download/i })
    expect(backend.bodies.at(-1)!.body).toMatchObject({ format: 'xlsx', scope: 'dashboard' })
  })

  it('CSV forces a single widget and sends displayed/underlying', async () => {
    const user = userEvent.setup()
    open()
    await user.selectOptions(screen.getByLabelText('Format'), 'csv')
    expect(screen.getByLabelText('What to export')).toBeDisabled()
    await user.selectOptions(screen.getByLabelText('Data'), 'underlying')
    await user.click(screen.getByRole('button', { name: 'Export' }))
    await screen.findByRole('button', { name: /download/i })
    expect(backend.bodies.at(-1)!.body).toMatchObject({
      format: 'csv',
      scope: 'widget',
      widget_id: 'w1',
      csv_data: 'underlying',
    })
  })
})
