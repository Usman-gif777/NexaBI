import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import type { AIStatus } from '@/features/ai/types'
import type { GenerationResult } from '@/features/ai/dashboard-types'
import { FakeBackend, renderApp } from '@/test/fake-backend'

let backend: FakeBackend
beforeEach(() => {
  backend = new FakeBackend()
  backend.install()
})
afterEach(() => vi.unstubAllGlobals())

const status = (over: Partial<AIStatus> = {}): AIStatus =>
  ({
    enabled: true,
    provider: 'deepseek',
    provider_supported: true,
    implemented_providers: ['deepseek'],
    planned_providers: [],
    model: 'deepseek-flash',
    model_has_price: true,
    known_models: ['deepseek-flash'],
    base_url_host: 'api.deepseek.com',
    api_key_configured: true,
    connection_state: 'untested',
    last_successful_test_at: null,
    last_error: null,
    limits: {},
    requests_today: 0,
    spent_this_month_usd: '0',
    cost_is_estimate: true,
    pricing_version: 'x',
    pricing_source: 'x',
    ...over,
  }) as AIStatus

const DRAFT = {
  project_id: 'p',
  data_source_id: null,
  title: 'Sales overview',
  description: '',
  filters: [],
  pages: [
    {
      id: 'pg1',
      name: 'Overview',
      description: '',
      widgets: [
        {
          id: 'w1',
          visualization_type: 'kpi',
          title: 'Total Sales',
          worksheet_id: 'ws',
          body: null,
          new_kpi: { name: 'Total Sales' },
          summary: 'Sum of Sales',
          notes: [],
          layout: null,
        },
      ],
    },
  ],
}

const kpiResult = {
  widget_id: 'w1',
  title: 'Total Sales',
  visualization_type: 'kpi',
  status: 'ok',
  message: null,
  source: {
    worksheet_id: 'ws',
    worksheet_name: 'Orders',
    data_source_filename: null,
    available: true,
    reason: null,
  },
  kpi: {
    name: 'Total Sales',
    calculation_type: 'aggregation',
    value: '1000',
    display: '1,000',
    format_type: 'number',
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
  calculated_at: '2026-12-01T00:00:00Z',
}

const result = (over: Partial<GenerationResult> = {}): GenerationResult => ({
  status: 'ready',
  message: 'Here is a dashboard.',
  draft: DRAFT as never,
  clarification_questions: [],
  assumptions: [],
  warnings: [],
  unsupported: [],
  issues: [],
  context: {
    worksheets_sent: 1,
    columns_sent: 4,
    column_names_withheld: 0,
    token_estimate: 300,
    truncated: false,
    warnings: [],
  },
  usage: {
    model: 'deepseek-flash',
    prompt_tokens: 300,
    completion_tokens: 100,
    estimated_cost_usd: '0.0001',
    duration_ms: 400,
    attempts: 1,
    cost_is_estimate: true,
  },
  preview: [kpiResult as never],
  conversation_id: 'c1',
  message_id: 'm1',
  ...over,
})

function serve(opts: { status?: AIStatus; generate?: () => Response } = {}) {
  backend.routes.push(
    {
      method: 'GET',
      pattern: /^\/ai\/status$/,
      handle: () => backend.json(opts.status ?? status()),
    },
    {
      method: 'POST',
      pattern: /^\/ai\/dashboard\/generate$/,
      handle: opts.generate ?? (() => backend.json(result())),
    },
    {
      method: 'POST',
      pattern: /^\/ai\/dashboard\/apply$/,
      handle: () =>
        backend.json(
          {
            dashboard_id: 'd1',
            name: 'Sales overview',
            status: 'draft',
            page_count: 1,
            widget_count: 1,
            created_kpis: [],
            dropped_widgets: [],
            warnings: [],
          },
          201,
        ),
    },
  )
  const p = backend.addProject({ name: 'Sales' })
  return p
}

async function pickProject(name = 'Sales') {
  const user = userEvent.setup()
  renderApp('/ai-builder')
  const select = await screen.findByLabelText('Project')
  await waitFor(() => expect(within(select).getByRole('option', { name })).toBeInTheDocument())
  await user.selectOptions(select, name)
  return user
}

describe('AI Builder', () => {
  it('explains honestly when AI is unavailable and disables the composer', async () => {
    serve({ status: status({ enabled: false }) })
    renderApp('/ai-builder')
    expect(await screen.findByText('AI is not available right now.')).toBeInTheDocument()
    expect(screen.getByLabelText('Message')).toBeDisabled()
    expect(screen.queryByRole('button', { name: /save/i })).not.toBeInTheDocument()
  })

  it('generates a validated draft with a real preview and no unimplemented actions', async () => {
    serve()
    const user = await pickProject()
    await user.type(screen.getByLabelText('Message'), 'Show total sales')
    await user.click(screen.getByRole('button', { name: /Generate/ }))
    expect(await screen.findByTestId('draft-preview')).toBeInTheDocument()
    expect(screen.getByLabelText('Total Sales: 1,000')).toBeInTheDocument()
    expect(screen.getByText('Valid')).toBeInTheDocument()
    for (const name of [/Save & open in builder/, /Save as new dashboard/, /Regenerate/, /Cancel/])
      expect(screen.getByRole('button', { name })).toBeEnabled()
    const sent = backend.bodies.find((b) => b.path === '/ai/dashboard/generate')?.body as Record<
      string,
      unknown
    >
    expect(sent.request).toBe('Show total sales')
    expect(sent).not.toHaveProperty('rows')
  })

  it('shows clarification questions without a draft and does not offer saving', async () => {
    serve({
      generate: () =>
        backend.json(
          result({
            status: 'needs_clarification',
            message: 'I need one thing first.',
            draft: null,
            preview: [],
            clarification_questions: ['Which date column should drive the trend?'],
          }),
        ),
    })
    const user = await pickProject()
    await user.type(screen.getByLabelText('Message'), 'trend')
    await user.click(screen.getByRole('button', { name: /Generate/ }))
    expect(await screen.findByText('Which date column should drive the trend?')).toBeInTheDocument()
    expect(screen.queryByTestId('ai-draft')).not.toBeInTheDocument()
  })

  it('requires an explicit choice before saving a partly valid draft', async () => {
    serve({
      generate: () =>
        backend.json(
          result({
            status: 'partial',
            issues: [
              {
                severity: 'error',
                code: 'unknown_column',
                message: 'Column not found.',
                page_index: 0,
                widget_index: 0,
                widget_title: 'Total Sales',
              },
            ],
          }),
        ),
    })
    const user = await pickProject()
    await user.type(screen.getByLabelText('Message'), 'x')
    await user.click(screen.getByRole('button', { name: /Generate/ }))
    const save = await screen.findByRole('button', { name: /Save as new dashboard/ })
    expect(save).toBeDisabled()
    expect(screen.getByText('Partly valid')).toBeInTheDocument()
    await user.click(screen.getByLabelText(/Leave out the widgets that failed/))
    expect(save).toBeEnabled()
  })

  it('saves as a new draft and reports it is not published', async () => {
    serve()
    const user = await pickProject()
    await user.type(screen.getByLabelText('Message'), 'x')
    await user.click(screen.getByRole('button', { name: /Generate/ }))
    await user.click(await screen.findByRole('button', { name: /Save as new dashboard/ }))
    expect(await screen.findByText(/It is not published/)).toBeInTheDocument()
    const applied = backend.bodies.find((b) => b.path === '/ai/dashboard/apply')?.body as Record<
      string,
      unknown
    >
    expect(applied.drop_invalid_widgets).toBe(false)
    expect(screen.queryByTestId('ai-draft')).not.toBeInTheDocument()
  })

  it('shows provider errors in the conversation with a retry', async () => {
    let n = 0
    serve({
      generate: () =>
        ++n === 1
          ? backend.json(
              { error: { code: 'ai_timeout', message: 'The AI provider timed out.' } },
              504,
            )
          : backend.json(result()),
    })
    const user = await pickProject()
    await user.type(screen.getByLabelText('Message'), 'x')
    await user.click(screen.getByRole('button', { name: /Generate/ }))
    expect(await screen.findByText('The AI provider timed out.')).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: /Retry/ }))
    expect(await screen.findByTestId('draft-preview')).toBeInTheDocument()
  })

  it('fills the message box from an example prompt', async () => {
    serve()
    const user = await pickProject()
    await user.click(screen.getByRole('button', { name: /Compare performance across regions/ }))
    expect(screen.getByLabelText('Message')).toHaveValue('Compare performance across regions.')
  })
})
