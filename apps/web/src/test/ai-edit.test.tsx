import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import type { AIStatus } from '@/features/ai/types'
import type { EditProposal } from '@/features/ai/edit-types'
import type {
  DashboardModel,
  DashboardWidgetModel,
  WidgetResult,
} from '@/features/dashboards/types'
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
const aiOn = {
  enabled: true,
  api_key_configured: true,
  provider: 'deepseek',
} as unknown as AIStatus

const W1 = {
  id: 'w1',
  dashboard_page_id: 'pg1',
  title: 'Total Sales',
  description: '',
  widget_type: 'kpi',
  visualization_type: 'kpi',
  configuration: cfg,
  layout_configuration: { x: 0, y: 0, w: 3, h: 2, min_w: 2, min_h: 2 },
  source_worksheet_id: 'ws1',
  source_definition: { type: 'kpi', kpi_id: 'k1' },
  position: 0,
} as unknown as DashboardWidgetModel

const kpiResult = (id: string, title: string): WidgetResult =>
  ({
    widget_id: id,
    title,
    visualization_type: 'kpi',
    status: 'ok',
    message: null,
    source: {
      worksheet_id: 'ws1',
      worksheet_name: 'Orders',
      data_source_filename: 'o.xlsx',
      available: true,
      reason: null,
    },
    kpi: {
      name: title,
      calculation_type: 'aggregation',
      value: '1000',
      display: '$1,000.00',
      format_type: 'currency',
      status: 'ok',
      message: null,
      comparison: null,
    },
    chart: null,
    scatter: null,
    table: null,
    calculations: [],
    warnings: [],
    dashboard_filter: null,
    calculated_at: NOW,
  }) as WidgetResult

function setup(proposal: EditProposal | (() => Response), ai: AIStatus | null = aiOn) {
  const dash = {
    id: 'd1',
    project_id: 'p1',
    project_name: 'Sales',
    name: 'Sales overview',
    description: '',
    status: 'draft',
    page_count: 1,
    widget_count: 1,
    created_at: NOW,
    updated_at: NOW,
    last_refreshed_at: null,
    config_version: 4,
    last_generated_at: NOW,
    generation_config: null,
    filters: [],
    pages: [
      {
        id: 'pg1',
        dashboard_id: 'd1',
        name: 'Overview',
        description: '',
        position: 0,
        widgets: [W1],
      },
    ],
  } as unknown as DashboardModel
  backend.routes.push(
    {
      method: 'GET',
      pattern: /^\/ai\/status$/,
      handle: () =>
        ai ? backend.json(ai) : backend.json({ error: { code: 'x', message: 'x' } }, 500),
    },
    { method: 'GET', pattern: /^\/dashboards\/d1$/, handle: () => backend.json(dash) },
    {
      method: 'POST',
      pattern: /^\/dashboards\/evaluate$/,
      handle: () => backend.json([kpiResult('w1', 'Total Sales')]),
    },
    { method: 'PUT', pattern: /^\/dashboards\/d1\/document$/, handle: () => backend.json(dash) },
    {
      method: 'POST',
      pattern: /^\/ai\/dashboard\/edit$/,
      handle: () => (typeof proposal === 'function' ? proposal() : backend.json(proposal)),
    },
  )
}

const base = (over: Partial<EditProposal> = {}): EditProposal => ({
  status: 'ready',
  message: 'Prepared 1 change.',
  changes: [],
  document: null,
  changed_widget_ids: [],
  preview: [],
  assumptions: [],
  clarification_questions: [],
  unsupported: [],
  warnings: [],
  context: null,
  usage: {
    model: 'deepseek-flash',
    prompt_tokens: 100,
    completion_tokens: 20,
    estimated_cost_usd: '0.0001',
    duration_ms: 5,
    attempts: 1,
    cost_is_estimate: true,
  },
  conversation_id: 'c1',
  message_id: 'm1',
  ...over,
})

const renamed = (): EditProposal => {
  const body = { ...W1, title: 'Revenue KPI', layout_configuration: W1.layout_configuration }
  return base({
    changes: [
      {
        index: 0,
        action: 'rename_widget',
        description: 'Rename “Total Sales” to “Revenue KPI”',
        status: 'applied',
        code: null,
        reason: null,
        widget_title: 'Revenue KPI',
        destructive: false,
      },
      {
        index: 1,
        action: 'remove_widget',
        description: 'Remove “Ghost”',
        status: 'rejected',
        code: 'unknown_widget',
        reason: 'That widget does not exist.',
        widget_title: null,
        destructive: false,
      },
    ],
    status: 'partial',
    document: {
      base_version: 4,
      name: 'Sales overview',
      description: '',
      pages: [
        {
          id: 'pg1',
          name: 'Overview',
          description: '',
          widgets: [{ id: 'w1', body: body as never }],
        },
      ],
      filters: [],
    },
    changed_widget_ids: ['w1'],
    preview: [kpiResult('w1', 'Revenue KPI')],
  })
}

async function openPanel() {
  const user = userEvent.setup()
  await user.click(await screen.findByRole('button', { name: /^Edit$/ }))
  await user.click(await screen.findByRole('button', { name: /Edit with AI/ }))
  return user
}
const puts = () => backend.bodies.filter((b) => b.method === 'PUT')

describe('Edit with AI', () => {
  it('is disabled with a reason when AI is not set up', async () => {
    setup(base(), { enabled: false, api_key_configured: false } as unknown as AIStatus)
    renderApp('/dashboards/d1')
    const user = userEvent.setup()
    await user.click(await screen.findByRole('button', { name: /^Edit$/ }))
    const b = await screen.findByRole('button', { name: /Edit with AI/ })
    await waitFor(() => expect(b).toBeDisabled())
    expect(b).toHaveAttribute('title', expect.stringMatching(/not set up/i))
  })

  it('shows the proposal, accepts it into the draft as one undoable step, and never saves', async () => {
    setup(renamed())
    renderApp('/dashboards/d1')
    const user = await openPanel()
    await user.type(screen.getByLabelText('What should change?'), 'rename the kpi')
    await user.click(screen.getByRole('button', { name: 'Propose changes' }))
    const proposal = await screen.findByTestId('edit-proposal')
    expect(within(proposal).getAllByTestId('edit-change-applied')).toHaveLength(1)
    expect(within(proposal).getByText(/That widget does not exist/)).toBeInTheDocument()
    expect(await screen.findAllByTestId('edit-preview-widget')).toHaveLength(1)
    // the request carries the editor's current draft and the version it is based on
    const sent = backend.bodies.find((b) => b.path === '/ai/dashboard/edit')!.body as {
      dashboard_id: string
      instruction: string
      document: { base_version: number; pages: { widgets: unknown[] }[] }
    }
    expect(sent.dashboard_id).toBe('d1')
    expect(sent.document.base_version).toBe(4)
    expect(sent.document.pages[0]!.widgets).toHaveLength(1)
    expect(puts()).toHaveLength(0)

    await user.click(screen.getByRole('button', { name: 'Accept changes' }))
    expect(await screen.findByRole('button', { name: 'Configure Revenue KPI' })).toBeInTheDocument()
    expect(puts()).toHaveLength(0) // nothing is persisted by accepting
    expect(within(toolbar()).getByRole('button', { name: 'Save' })).toBeEnabled()
    await user.click(screen.getByRole('button', { name: 'Undo' }))
    expect(await screen.findByRole('button', { name: 'Configure Total Sales' })).toBeInTheDocument()
    expect(within(toolbar()).getByRole('button', { name: 'Save' })).toBeDisabled()
  })

  it('rejecting leaves the draft untouched', async () => {
    setup(renamed())
    renderApp('/dashboards/d1')
    const user = await openPanel()
    await user.type(screen.getByLabelText('What should change?'), 'rename')
    await user.click(screen.getByRole('button', { name: 'Propose changes' }))
    await user.click(await screen.findByRole('button', { name: 'Reject' }))
    expect(screen.queryByTestId('edit-proposal')).not.toBeInTheDocument()
    await user.keyboard('{Escape}')
    expect(screen.getByRole('button', { name: 'Configure Total Sales' })).toBeInTheDocument()
    expect(within(toolbar()).getByRole('button', { name: 'Save' })).toBeDisabled()
  })

  it('warns about destructive changes', async () => {
    const p = renamed()
    p.changes[0] = { ...p.changes[0]!, action: 'remove_widget', destructive: true }
    setup(p)
    renderApp('/dashboards/d1')
    const user = await openPanel()
    await user.type(screen.getByLabelText('What should change?'), 'remove it')
    await user.click(screen.getByRole('button', { name: 'Propose changes' }))
    expect(await screen.findByRole('alert')).toHaveTextContent(/removes widgets, pages or filters/i)
    expect(screen.getByText('Removes')).toBeInTheDocument()
  })

  it('asks for clarification without offering to accept anything', async () => {
    setup(
      base({
        status: 'needs_clarification',
        message: 'I need more detail.',
        clarification_questions: ['Which chart do you mean?'],
      }),
    )
    renderApp('/dashboards/d1')
    const user = await openPanel()
    await user.type(screen.getByLabelText('What should change?'), 'change the chart')
    await user.click(screen.getByRole('button', { name: 'Propose changes' }))
    expect(await screen.findByTestId('edit-clarification')).toHaveTextContent(
      'Which chart do you mean?',
    )
    expect(screen.queryByRole('button', { name: 'Accept changes' })).not.toBeInTheDocument()
    expect(screen.getByText('Nothing was changed.')).toBeInTheDocument()
  })

  it('shows an error and keeps the dashboard unchanged', async () => {
    setup(() =>
      backend.json(
        { error: { code: 'ai_unavailable', message: 'The AI provider could not be reached.' } },
        502,
      ),
    )
    renderApp('/dashboards/d1')
    const user = await openPanel()
    await user.type(screen.getByLabelText('What should change?'), 'rename')
    await user.click(screen.getByRole('button', { name: 'Propose changes' }))
    expect(await screen.findByRole('alert')).toHaveTextContent(/could not be reached.*not changed/i)
    expect(screen.queryByRole('button', { name: 'Accept changes' })).not.toBeInTheDocument()
  })
})

const toolbar = () => screen.getByRole('toolbar', { name: 'Dashboard actions' })
