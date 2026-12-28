import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import type { AIStatus } from '@/features/ai/types'
import type { ChatResult, InsightsResult, VerifiedAnswer } from '@/features/ai/chat-types'
import { FakeBackend, renderApp } from '@/test/fake-backend'

let backend: FakeBackend
beforeEach(() => {
  backend = new FakeBackend()
  backend.install()
})
afterEach(() => vi.unstubAllGlobals())

const status = {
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
} as unknown as AIStatus

const answer: VerifiedAnswer = {
  source: 'bi_engine',
  intent: 'grouped',
  metric: 'sum of Sales',
  aggregation: 'sum',
  worksheet: 'Orders',
  dimension: 'Region',
  filters: ['Region equals North'],
  period: null,
  definition: "Sum of Sales in worksheet 'Orders', grouped by Region; filters: Region equals North",
  status: 'ok',
  value: null,
  display: null,
  rows: [
    { label: 'North', is_empty: false, value: '300', display: '300.00', records: 2 },
    { label: 'East', is_empty: false, value: '400', display: '400.00', records: 1 },
  ],
  total_groups: 2,
  groups_truncated: false,
  comparison: null,
  records_total: 5,
  records_in_scope: 3,
  records_with_value: 3,
  records_excluded: 1,
  missing_note:
    '1 record(s) in scope have no value for this field and are excluded, not counted as zero.',
  warnings: [],
  formula: '',
}

const chat = (over: Partial<ChatResult> = {}): ChatResult => ({
  status: 'answered',
  message: 'North is 300.00 and East is 400.00.',
  answer,
  explanation: { summary: 'North is 300.00 and East is 400.00.', notes: [], source: 'ai' },
  clarification_questions: [],
  assumptions: [],
  unsupported_reason: null,
  suggested_questions: ['Show Sales by month.'],
  context: null,
  usage: null,
  conversation_id: 'c1',
  message_id: 'm1',
  ...over,
})

const insights = (over: Partial<InsightsResult> = {}): InsightsResult => ({
  status: 'ok',
  kind: 'summary',
  worksheet: 'Orders',
  headline: 'Orders overview',
  facts: [
    { id: 'M1', label: 'Record count', value: '5', detail: null },
    { id: 'M2', label: 'Sum of Sales', value: '1,000.00', detail: '5 records with a value' },
  ],
  findings: [{ text: 'Sum of Sales is 1,000.00.', fact_ids: ['M2'] }],
  interpretations: [{ text: 'The total may reflect a small sample.', fact_ids: [] }],
  recommendations: ['Add a chart by region.'],
  data_quality: [],
  suggested_questions: ['Which Region has the highest Sales?'],
  suggested_widgets: [],
  narrative_source: 'ai',
  dropped_ai_items: 2,
  warnings: [],
  usage: null,
  context: null,
  conversation_id: 'c2',
  ...over,
})

function serve(opts: { chat?: () => Response; insights?: () => Response } = {}) {
  backend.routes.push(
    { method: 'GET', pattern: /^\/ai\/status$/, handle: () => backend.json(status) },
    {
      method: 'GET',
      pattern: /^\/ai\/conversations$/,
      handle: () => backend.json({ items: [], total: 0, page: 1, page_size: 20 }),
    },
    { method: 'POST', pattern: /^\/ai\/chat$/, handle: opts.chat ?? (() => backend.json(chat())) },
    {
      method: 'POST',
      pattern: /^\/ai\/insights$/,
      handle: opts.insights ?? (() => backend.json(insights())),
    },
    {
      method: 'GET',
      pattern: /^\/data-sources\/[^/]+\/worksheets$/,
      handle: () =>
        backend.json([
          { id: 'ws1', data_source_id: 'ds', name: 'Orders', status: 'processed', total_rows: 5 },
        ]),
    },
  )
  const project = backend.addProject({ name: 'Sales' })
  backend.addDataSource(project, { status: 'processed' })
  return project
}

async function open(tab: string) {
  const user = userEvent.setup()
  renderApp('/ai-builder')
  const select = await screen.findByLabelText('Project')
  await waitFor(() =>
    expect(within(select).getByRole('option', { name: 'Sales' })).toBeInTheDocument(),
  )
  await user.selectOptions(select, 'Sales')
  await user.click(screen.getByRole('tab', { name: tab }))
  return user
}

describe('Ask your data', () => {
  it('shows a verified answer with its definition, filters, records and missing-value note', async () => {
    serve()
    const user = await open('Ask your data')
    await user.type(screen.getByLabelText('Question'), 'sales by region for North')
    await user.click(screen.getByRole('button', { name: /^Ask$/ }))
    const card = await screen.findByTestId('verified-answer')
    expect(within(card).getByText('Verified by the BI engine')).toBeInTheDocument()
    expect(within(card).getByText('400.00')).toBeInTheDocument()
    expect(within(card).getByText('Region equals North')).toBeInTheDocument()
    expect(within(card).getByText(/3 in scope of 5, 1 without a value/)).toBeInTheDocument()
    expect(within(card).getByText(/not counted as zero/)).toBeInTheDocument()
    expect(within(card).getByText(/Sum of Sales in worksheet 'Orders'/)).toBeInTheDocument()
  })

  it('keeps the conversation for follow-ups and offers suggested questions', async () => {
    serve()
    const user = await open('Ask your data')
    await user.type(screen.getByLabelText('Question'), 'sales by region')
    await user.click(screen.getByRole('button', { name: /^Ask$/ }))
    await screen.findByTestId('verified-answer')
    await user.click(screen.getByRole('button', { name: 'Show Sales by month.' }))
    await waitFor(() => expect(backend.bodies.filter((b) => b.path === '/ai/chat')).toHaveLength(2))
    const second = backend.bodies.filter((b) => b.path === '/ai/chat')[1]!.body as Record<
      string,
      unknown
    >
    expect(second.conversation_id).toBe('c1')
  })

  it('shows clarification questions and unsupported reasons without inventing an answer', async () => {
    let n = 0
    serve({
      chat: () =>
        ++n === 1
          ? backend.json(
              chat({
                status: 'needs_clarification',
                message: 'I need one more detail before I can answer.',
                answer: null,
                explanation: null,
                clarification_questions: ['Which date column should drive the trend?'],
              }),
            )
          : backend.json(
              chat({
                status: 'unsupported',
                message: 'Forecasting is not supported.',
                answer: null,
                explanation: null,
              }),
            ),
    })
    const user = await open('Ask your data')
    await user.type(screen.getByLabelText('Question'), 'trend')
    await user.click(screen.getByRole('button', { name: /^Ask$/ }))
    expect(await screen.findByText('Which date column should drive the trend?')).toBeInTheDocument()
    await user.type(screen.getByLabelText('Question'), 'forecast next year')
    await user.click(screen.getByRole('button', { name: /^Ask$/ }))
    expect(await screen.findByText('Forecasting is not supported.')).toBeInTheDocument()
    expect(
      screen.getByText(/Nothing was calculated, and nothing was substituted/),
    ).toBeInTheDocument()
    expect(screen.queryByTestId('verified-answer')).not.toBeInTheDocument()
  })

  it('reports provider errors with a retry', async () => {
    let n = 0
    serve({
      chat: () =>
        ++n === 1
          ? backend.json(
              { error: { code: 'ai_timeout', message: 'The AI provider timed out.' } },
              504,
            )
          : backend.json(chat()),
    })
    const user = await open('Ask your data')
    await user.type(screen.getByLabelText('Question'), 'x')
    await user.click(screen.getByRole('button', { name: /^Ask$/ }))
    expect(await screen.findByText('The AI provider timed out.')).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: /Retry/ }))
    expect(await screen.findByTestId('verified-answer')).toBeInTheDocument()
  })
})

describe('Insights', () => {
  it('separates verified facts from AI wording and unverified interpretations', async () => {
    serve()
    const user = await open('Insights')
    await user.selectOptions(await screen.findByLabelText('Data source'), 'report.xlsx')
    await user.click(await screen.findByRole('button', { name: /Get insights/ }))
    const res = await screen.findByTestId('insights-result')
    const facts = within(res).getByRole('region', { name: 'Verified facts' })
    expect(within(facts).getByText('1,000.00')).toBeInTheDocument()
    const interp = within(res).getByRole('region', { name: 'Possible interpretations' })
    expect(within(interp).getByText('not verified')).toBeInTheDocument()
    expect(within(res).getByText(/2 AI statement\(s\) were removed/)).toBeInTheDocument()
  })

  it('a suggested question jumps to the Ask tab', async () => {
    serve()
    const user = await open('Insights')
    await user.selectOptions(await screen.findByLabelText('Data source'), 'report.xlsx')
    await user.click(await screen.findByRole('button', { name: /Get insights/ }))
    await user.click(
      await screen.findByRole('button', { name: 'Which Region has the highest Sales?' }),
    )
    expect(await screen.findByLabelText('Question')).toHaveValue(
      'Which Region has the highest Sales?',
    )
  })
})
