import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { FakeBackend, renderApp } from '@/test/fake-backend'

let backend: FakeBackend
beforeEach(() => {
  backend = new FakeBackend()
  backend.install()
})
afterEach(() => vi.unstubAllGlobals())

const slot = (key: string, label: string, kind: string, required: boolean) => ({
  key,
  label,
  kind,
  required,
  help: 'Help.',
})
const TEMPLATE = {
  id: 'sales',
  name: 'Sales Dashboard',
  description: 'Revenue by product.',
  icon: 'shopping-cart',
  notes: '',
  kpi_count: 4,
  chart_count: 5,
  slots: [
    slot('revenue', 'Revenue', 'numeric', true),
    slot('product', 'Product', 'categorical', true),
  ],
}

function route(method: string, pattern: RegExp, handle: (b: unknown) => Response) {
  backend.routes.push({ method, pattern, handle: (_m, b) => handle(b) })
}

describe('Dashboard templates page', () => {
  it('lists real templates and builds a draft only from the mapped columns', async () => {
    const user = userEvent.setup()
    const p = backend.addProject({ name: 'Shop' })
    const ds = backend.addDataSource(p, { status: 'processed', original_filename: 'shop.xlsx' })
    route('GET', /^\/dashboard-templates$/, () => backend.json([TEMPLATE]))
    route('GET', new RegExp(`^/data-sources/${ds.id}/worksheets$`), () =>
      backend.json([
        { id: 'w1', data_source_id: ds.id, name: 'Sheet1', status: 'processed', is_hidden: false },
      ]),
    )
    route('GET', /^\/worksheets\/w1\/columns$/, () =>
      backend.json([
        { id: 'c1', display_name: 'Amount', inferred_type: 'decimal' },
        { id: 'c2', display_name: 'Item', inferred_type: 'text' },
      ]),
    )
    route('POST', /^\/dashboard-templates\/sales\/preview$/, () =>
      backend.json({
        template_id: 'sales',
        kpis: [{ kind: 'kpi', title: 'Total Amount' }],
        charts: [{ kind: 'chart', title: 'Amount by Item' }],
        skipped: [
          { kind: 'chart', title: 'Amount over time', reason: 'Needs a column for: Date.' },
        ],
      }),
    )
    route('POST', /^\/dashboard-templates\/sales\/apply$/, () => backend.json({ id: 'd-new' }, 201))

    renderApp('/templates')
    expect(await screen.findByText('Sales Dashboard')).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Use template' }))
    const dialog = await screen.findByRole('dialog')
    expect(within(dialog).getByRole('button', { name: 'Create dashboard' })).toBeDisabled()

    await user.selectOptions(within(dialog).getByLabelText('Project'), p.id)
    await user.selectOptions(await within(dialog).findByLabelText(/Data source/), ds.id)
    await user.selectOptions(await within(dialog).findByLabelText('Worksheet'), 'w1')
    // each slot only offers columns of the right kind
    const rev = await within(dialog).findByLabelText(/Revenue/)
    expect(within(rev).queryByRole('option', { name: 'Item' })).toBeNull()
    await user.selectOptions(rev, 'c1')
    await user.selectOptions(within(dialog).getByLabelText(/Product/), 'c2')
    await user.click(within(dialog).getByRole('button', { name: 'Preview' }))
    expect(await within(dialog).findByText(/Needs a column for: Date/)).toBeInTheDocument()
    await user.click(within(dialog).getByRole('button', { name: 'Create dashboard' }))
    await waitFor(() => {
      const call = backend.bodies.find((b) => b.path.endsWith('/sales/apply'))
      expect(call?.body).toMatchObject({
        worksheet_id: 'w1',
        mapping: { revenue: 'c1', product: 'c2' },
      })
    })
  })
})
