import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import type {
  AIHistoryItem,
  AIHistoryPage,
  AIStatus,
  AIUsage,
  ConnectionTestResult,
} from '@/features/ai/types'
import { FakeBackend, renderApp } from '@/test/fake-backend'

let backend: FakeBackend
beforeEach(() => {
  backend = new FakeBackend()
  backend.install()
})
afterEach(() => {
  vi.unstubAllGlobals()
  document.documentElement.classList.remove('dark')
})

const status = (over: Partial<AIStatus> = {}): AIStatus => ({
  enabled: true,
  provider: 'deepseek',
  provider_supported: true,
  implemented_providers: ['deepseek'],
  planned_providers: ['gemini'],
  model: 'deepseek-flash',
  model_has_price: true,
  known_models: ['deepseek-flash', 'deepseek-v4-pro'],
  base_url_host: 'api.deepseek.com',
  api_key_configured: true,
  connection_state: 'untested',
  last_successful_test_at: null,
  last_error: null,
  limits: {
    monthly_budget_usd: '5.00',
    max_requests_per_day: 100,
    max_request_tokens: 12000,
    max_output_tokens: 2048,
    request_timeout_seconds: 60,
    max_retries: 1,
  },
  requests_today: 0,
  spent_this_month_usd: '0',
  cost_is_estimate: true,
  pricing_version: '2026-11-30',
  pricing_source: 'https://api-docs.deepseek.com/quick_start/pricing',
  ...over,
})

const usage = (over: Partial<AIUsage['totals']> = {}): AIUsage => ({
  period: 'month',
  totals: {
    total_requests: 0,
    successful_requests: 0,
    failed_requests: 0,
    blocked_requests: 0,
    prompt_tokens: 0,
    completion_tokens: 0,
    total_tokens: 0,
    cached_prompt_tokens: 0,
    requests_without_usage: 0,
    estimated_cost_usd: '0',
    ...over,
  },
  budget: { monthly_budget_usd: '5.00', spent_usd: '0', remaining_usd: '5.00', percent_used: 0 },
  daily: { limit: 100, used: 0 },
  cost_is_estimate: true,
  note: 'Costs are estimates from the token counts the provider reported.',
})

const row = (over: Partial<AIHistoryItem> = {}): AIHistoryItem => ({
  id: crypto.randomUUID(),
  created_at: '2026-11-20T12:00:00Z',
  provider: 'deepseek',
  model: 'deepseek-flash',
  request_type: 'connection_test',
  status: 'success',
  prompt_tokens: 20,
  completion_tokens: 1,
  total_tokens: 21,
  usage_reported: true,
  estimated_cost_usd: '0.00000300',
  request_duration_ms: 400,
  error_code: null,
  error_message: null,
  ...over,
})

interface Served {
  status?: AIStatus | Response
  usage?: AIUsage | Response
  history?: AIHistoryItem[] | Response
  test?: ConnectionTestResult | Response
}

function serve(s: Served) {
  const reply = (v: unknown) => (v instanceof Response ? v : backend.json(v))
  backend.routes.push(
    { method: 'GET', pattern: /^\/ai\/status$/, handle: () => reply(s.status ?? status()) },
    { method: 'GET', pattern: /^\/ai\/usage$/, handle: () => reply(s.usage ?? usage()) },
    {
      method: 'GET',
      pattern: /^\/ai\/usage\/history$/,
      handle: () => {
        if (s.history instanceof Response) return s.history
        const items = s.history ?? []
        const page: AIHistoryPage = { items, total: items.length, page: 1, page_size: 8 }
        return backend.json(page)
      },
    },
    {
      method: 'POST',
      pattern: /^\/ai\/test-connection$/,
      handle: () => reply(s.test ?? { ok: true }),
    },
  )
}

const errorResponse = (code: string, message: string, statusCode = 500) =>
  backend.json({ error: { code, message } }, statusCode)

async function openSettings() {
  renderApp('/settings')
  return screen.findByRole('heading', { name: 'AI assistant' })
}

describe('AI settings section', () => {
  it('shows enabled status, provider, model, key configured and the untested connection', async () => {
    serve({})
    await openSettings()
    expect(await screen.findByText('Enabled')).toBeInTheDocument()
    expect(screen.getByText('deepseek · deepseek-flash')).toBeInTheDocument()
    expect(screen.getByText('Configured')).toBeInTheDocument()
    expect(screen.getByText('Not tested yet')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Test connection' })).toBeEnabled()
  })

  it('never makes a request that could send a prompt or call the provider by itself', async () => {
    serve({})
    await openSettings()
    await screen.findByText('Enabled')
    expect(backend.requests.some((r) => r.startsWith('POST /ai/'))).toBe(false)
  })

  it('shows disabled state with admin guidance and a disabled test button', async () => {
    serve({ status: status({ enabled: false, connection_state: 'disabled' }) })
    await openSettings()
    expect(await screen.findByText('Disabled')).toBeInTheDocument()
    expect(screen.getByRole('note')).toHaveTextContent('AI_ENABLED=true')
    expect(screen.getByRole('button', { name: 'Test connection' })).toBeDisabled()
  })

  it('shows the missing-key configuration message pointing at the backend environment', async () => {
    serve({
      status: status({ api_key_configured: false, connection_state: 'not_configured' }),
    })
    await openSettings()
    expect(await screen.findAllByText('Not configured')).toHaveLength(2) // key badge + connection badge
    expect(screen.getByRole('note')).toHaveTextContent(/DEEPSEEK_API_KEY.*backend environment/)
    expect(screen.getByRole('button', { name: 'Test connection' })).toBeDisabled()
  })

  it('says plainly when the provider is not implemented', async () => {
    serve({
      status: status({
        provider: 'openai',
        provider_supported: false,
        connection_state: 'unsupported_provider',
      }),
    })
    await openSettings()
    expect(await screen.findByRole('note')).toHaveTextContent(/not implemented/)
  })

  it('test connection: loading, then success message', async () => {
    const user = userEvent.setup()
    let release: (r: Response) => void = () => {}
    const pending = new Promise<Response>((res) => (release = res))
    serve({})
    const fetchMock = vi.mocked(fetch)
    const original = fetchMock.getMockImplementation()!
    fetchMock.mockImplementation((input, init) =>
      String(input).endsWith('/ai/test-connection') ? pending : original(input, init),
    )
    await openSettings()
    await user.click(await screen.findByRole('button', { name: 'Test connection' }))
    expect(await screen.findByRole('button', { name: 'Testing…' })).toBeDisabled()
    const ok: ConnectionTestResult = {
      ok: true,
      state: 'ok',
      message: 'Connected. The provider accepted the key and answered.',
      error_code: null,
      provider: 'deepseek',
      model: 'deepseek-flash',
      latency_ms: 321,
      tested_at: '2026-11-20T12:00:00Z',
      prompt_tokens: 20,
      completion_tokens: 1,
      estimated_cost_usd: '0.000003',
    }
    release(backend.json(ok))
    expect(await screen.findByRole('status')).toHaveTextContent('Connected. The provider accepted')
    expect(screen.getByRole('status')).toHaveTextContent('321 ms')
  })

  it('test connection: failure is shown and the status is refreshed', async () => {
    const user = userEvent.setup()
    const failed: ConnectionTestResult = {
      ok: false,
      state: 'failed',
      message: 'The AI provider rejected the API key.',
      error_code: 'ai_auth_failed',
      provider: 'deepseek',
      model: 'deepseek-flash',
      latency_ms: null,
      tested_at: '2026-11-20T12:00:00Z',
      prompt_tokens: null,
      completion_tokens: null,
      estimated_cost_usd: null,
    }
    serve({ test: failed })
    await openSettings()
    await user.click(await screen.findByRole('button', { name: 'Test connection' }))
    expect(await screen.findByRole('status')).toHaveTextContent('rejected the API key')
    await waitFor(() =>
      expect(backend.requests.filter((r) => r === 'GET /ai/status').length).toBeGreaterThan(1),
    )
  })

  it('test connection: a network/HTTP failure shows an alert', async () => {
    const user = userEvent.setup()
    serve({ test: errorResponse('http_error', 'Request failed with status 500.', 500) })
    await openSettings()
    await user.click(await screen.findByRole('button', { name: 'Test connection' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('Request failed')
  })

  it('shows usage: requests, tokens, estimated spend against the budget', async () => {
    serve({
      usage: {
        ...usage({
          total_requests: 12,
          failed_requests: 2,
          blocked_requests: 1,
          prompt_tokens: 12345,
          completion_tokens: 678,
        }),
        budget: {
          monthly_budget_usd: '5.00',
          spent_usd: '0.42',
          remaining_usd: '4.58',
          percent_used: 8.4,
        },
        daily: { limit: 100, used: 3 },
      },
    })
    await openSettings()
    expect(await screen.findByText('12,345')).toBeInTheDocument()
    expect(screen.getByText('678')).toBeInTheDocument()
    expect(screen.getByText('$0.42 of $5.00')).toBeInTheDocument()
    expect(screen.getByText('2 failed · 1 blocked')).toBeInTheDocument()
    expect(screen.getByText('Today: 3 of 100 requests')).toBeInTheDocument()
    expect(screen.getByRole('progressbar', { name: 'Monthly budget used' })).toHaveAttribute(
      'aria-valuenow',
      '8',
    )
    expect(screen.getByText(/Costs are estimates/)).toBeInTheDocument()
  })

  it('shows an empty history state', async () => {
    serve({ history: [] })
    await openSettings()
    expect(await screen.findByText('No AI requests yet')).toBeInTheDocument()
  })

  it('lists history with tokens, sub-cent cost, and error messages', async () => {
    serve({
      history: [
        row(),
        row({
          status: 'error',
          error_code: 'ai_timeout',
          error_message: 'The AI provider did not answer in time.',
          usage_reported: false,
          prompt_tokens: null,
          completion_tokens: null,
          estimated_cost_usd: null,
        }),
      ],
    })
    await openSettings()
    const table = await screen.findByRole('table')
    expect(within(table).getByText('20 / 1')).toBeInTheDocument()
    expect(within(table).getByText('$0.000003')).toBeInTheDocument()
    expect(within(table).getByText('The AI provider did not answer in time.')).toBeInTheDocument()
    expect(within(table).getByText('not reported')).toBeInTheDocument()
  })

  it('filters history to errors via the API', async () => {
    const user = userEvent.setup()
    serve({ history: [] })
    await openSettings()
    await screen.findByText('No AI requests yet')
    await user.click(screen.getByRole('button', { name: 'Errors only' }))
    expect(await screen.findByText('No errors recorded')).toBeInTheDocument()
    expect(
      backend.requests.some((r) => r.includes('/ai/usage/history') && r.includes('status=error')),
    ).toBe(true)
  })

  it('shows a retryable error when status cannot be loaded, without breaking the rest of Settings', async () => {
    serve({ status: errorResponse('internal_error', 'Boom', 500) })
    await openSettings()
    expect(await screen.findByText('Could not load AI status')).toBeInTheDocument()
    expect(screen.getByRole('heading', { name: 'Appearance' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Try again' })).toBeInTheDocument()
  })

  it('shows usage and history errors independently', async () => {
    serve({
      usage: errorResponse('internal_error', 'usage down', 500),
      history: errorResponse('internal_error', 'history down', 500),
    })
    await openSettings()
    expect(await screen.findByText('Could not load usage')).toBeInTheDocument()
    expect(await screen.findByText('Could not load history')).toBeInTheDocument()
    expect(await screen.findByText('Enabled')).toBeInTheDocument()
  })

  it('renders under the dark theme class', async () => {
    document.documentElement.classList.add('dark')
    serve({ history: [row()] })
    await openSettings()
    expect(await screen.findByRole('table')).toBeInTheDocument()
  })

  it('never displays or requests an API key anywhere', async () => {
    serve({})
    await openSettings()
    await screen.findByText('Enabled')
    expect(document.body.textContent).not.toMatch(/sk-[A-Za-z0-9]/)
    expect(document.querySelector('input[type="password"], input[name*="key" i]')).toBeNull()
  })
})
