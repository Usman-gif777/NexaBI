/** Mirrors backend/app/ai/schemas.py. Decimal values arrive as strings (exact), never floats. */
export type ConnectionState =
  'disabled' | 'unsupported_provider' | 'not_configured' | 'untested' | 'ok' | 'failing'

export interface AIStatus {
  enabled: boolean
  provider: string
  provider_supported: boolean
  implemented_providers: string[]
  planned_providers: string[]
  model: string
  model_has_price: boolean
  known_models: string[]
  base_url_host: string
  api_key_configured: boolean
  connection_state: ConnectionState
  last_successful_test_at: string | null
  last_error: { code: string; message: string; at: string } | null
  limits: {
    monthly_budget_usd: string
    max_requests_per_day: number
    max_request_tokens: number
    max_output_tokens: number
    request_timeout_seconds: number
    max_retries: number
  }
  requests_today: number
  spent_this_month_usd: string
  cost_is_estimate: boolean
  pricing_version: string
  pricing_source: string
}

export interface ConnectionTestResult {
  ok: boolean
  state: 'ok' | 'failed' | 'disabled' | 'not_configured' | 'unsupported_provider' | 'blocked'
  message: string
  error_code: string | null
  provider: string
  model: string
  latency_ms: number | null
  tested_at: string
  prompt_tokens: number | null
  completion_tokens: number | null
  estimated_cost_usd: string | null
}

export interface AIUsage {
  period: 'month' | 'today' | 'all'
  /** 'own' = only your requests (ordinary users); 'all' = everyone's (administrators). */
  scope?: 'own' | 'all'
  totals: {
    total_requests: number
    successful_requests: number
    failed_requests: number
    blocked_requests: number
    prompt_tokens: number
    completion_tokens: number
    total_tokens: number
    cached_prompt_tokens: number
    requests_without_usage: number
    estimated_cost_usd: string
  }
  budget: {
    monthly_budget_usd: string
    spent_usd: string
    remaining_usd: string
    percent_used: number | null
  }
  daily: { limit: number; used: number }
  cost_is_estimate: boolean
  note: string
}

export interface AIHistoryItem {
  id: string
  created_at: string
  provider: string
  model: string
  request_type: string
  status: 'success' | 'error' | 'blocked'
  prompt_tokens: number | null
  completion_tokens: number | null
  total_tokens: number | null
  usage_reported: boolean
  estimated_cost_usd: string | null
  request_duration_ms: number | null
  error_code: string | null
  error_message: string | null
}

export interface AIHistoryPage {
  items: AIHistoryItem[]
  total: number
  page: number
  page_size: number
}
