import { useState } from 'react'
import { CheckCircle2, Loader2, Plug, ScrollText, XCircle } from 'lucide-react'
import { EmptyState } from '@/components/common/empty-state'
import { ErrorState } from '@/components/common/error-state'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Skeleton } from '@/components/ui/skeleton'
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@/components/ui/table'
import {
  useAIAvailability,
  useAIHistory,
  useAIStatus,
  useAIUsage,
  useTestConnection,
} from '@/features/ai/api'
import { useMe } from '@/features/auth/api'
import { usd } from '@/features/ai/format'
import type { AIStatus, ConnectionState } from '@/features/ai/types'

const STATE_LABEL: Record<ConnectionState, string> = {
  disabled: 'AI disabled',
  unsupported_provider: 'Provider not implemented',
  not_configured: 'Not configured',
  untested: 'Not tested yet',
  ok: 'Connected',
  failing: 'Last test failed',
}

const STATE_VARIANT: Record<ConnectionState, 'success' | 'warning' | 'secondary'> = {
  disabled: 'secondary',
  unsupported_provider: 'warning',
  not_configured: 'warning',
  untested: 'secondary',
  ok: 'success',
  failing: 'warning',
}

const nf = new Intl.NumberFormat()
const when = (iso: string | null) => (iso ? new Date(iso).toLocaleString() : '—')

function guidance(status: AIStatus): string | null {
  if (!status.enabled)
    return 'AI is turned off. An administrator can enable it by setting AI_ENABLED=true in the backend environment and restarting the backend. NexaBI works fully without it.'
  if (!status.provider_supported)
    return `The provider “${status.provider}” is not implemented in this version. Only ${status.implemented_providers.join(', ')} is available.`
  if (!status.api_key_configured)
    return 'No API key is configured. An administrator must set DEEPSEEK_API_KEY in the backend environment (never in the browser) and restart the backend.'
  return null
}

/** Ordinary users: whether AI works, and their OWN usage. Configuration, limits and spend are administrator-only. */
function AIUserSection() {
  const availability = useAIAvailability()
  const usage = useAIUsage()
  const t = usage.data?.totals
  return (
    <Card aria-labelledby="ai-settings-title">
      <CardHeader>
        <CardTitle id="ai-settings-title">AI assistant</CardTitle>
        <CardDescription>
          AI settings are managed by an administrator of this server. NexaBI works fully without AI.
        </CardDescription>
      </CardHeader>
      <CardContent className="space-y-4 text-sm">
        <p>
          Status:{' '}
          {availability.data ? (
            <Badge variant={availability.data.available ? 'success' : 'secondary'}>
              {availability.data.available ? 'Available' : 'Not available'}
            </Badge>
          ) : (
            <span className="text-muted-foreground">checking…</span>
          )}
        </p>
        {t && (
          <p data-testid="own-usage">
            Your AI requests this month: <strong>{t.total_requests}</strong> ·{' '}
            {t.total_tokens.toLocaleString()} tokens. Only your own requests are shown.
          </p>
        )}
        {usage.isError && <p className="text-destructive">{usage.error.message}</p>}
      </CardContent>
    </Card>
  )
}

export function AISettingsSection() {
  const me = useMe().data
  if (me && !me.is_admin) return <AIUserSection />
  return <AIAdminSection />
}

function AIAdminSection() {
  const status = useAIStatus()
  const usage = useAIUsage()
  const test = useTestConnection()
  const [historyFilter, setHistoryFilter] = useState<'' | 'error'>('')
  const [page, setPage] = useState(1)
  const history = useAIHistory(page, historyFilter)

  const s = status.data
  const canTest = !!s && s.enabled && s.provider_supported && s.api_key_configured

  return (
    <Card aria-labelledby="ai-settings-title">
      <CardHeader>
        <CardTitle id="ai-settings-title">AI assistant</CardTitle>
        <CardDescription>
          Foundation only: provider connection, limits and usage tracking. No AI features are
          available yet. The API key lives in the backend environment and is never shown here.
        </CardDescription>
      </CardHeader>
      <CardContent className="space-y-6">
        {status.isPending && (
          <div className="space-y-2" aria-label="Loading AI status">
            <Skeleton className="h-5 w-1/3" />
            <Skeleton className="h-5 w-2/3" />
          </div>
        )}
        {status.isError && (
          <ErrorState
            title="Could not load AI status"
            message={status.error.message}
            onRetry={() => void status.refetch()}
          />
        )}
        {s && (
          <>
            <dl className="grid gap-4 text-sm sm:grid-cols-2 lg:grid-cols-4">
              <div>
                <dt className="text-muted-foreground">AI</dt>
                <dd className="mt-1">
                  <Badge variant={s.enabled ? 'success' : 'secondary'}>
                    {s.enabled ? 'Enabled' : 'Disabled'}
                  </Badge>
                </dd>
              </div>
              <div>
                <dt className="text-muted-foreground">Provider · model</dt>
                <dd className="mt-1 font-medium">
                  {s.provider} · {s.model}
                </dd>
              </div>
              <div>
                <dt className="text-muted-foreground">API key</dt>
                <dd className="mt-1">
                  <Badge variant={s.api_key_configured ? 'success' : 'warning'}>
                    {s.api_key_configured ? 'Configured' : 'Not configured'}
                  </Badge>
                </dd>
              </div>
              <div>
                <dt className="text-muted-foreground">Connection</dt>
                <dd className="mt-1">
                  <Badge variant={STATE_VARIANT[s.connection_state]}>
                    {STATE_LABEL[s.connection_state]}
                  </Badge>
                </dd>
              </div>
              <div>
                <dt className="text-muted-foreground">Last successful test</dt>
                <dd className="mt-1">{when(s.last_successful_test_at)}</dd>
              </div>
              <div className="sm:col-span-2">
                <dt className="text-muted-foreground">Last error</dt>
                <dd className="mt-1">
                  {s.last_error ? `${s.last_error.message} (${when(s.last_error.at)})` : 'None'}
                </dd>
              </div>
            </dl>

            {guidance(s) && (
              <p role="note" className="rounded-lg border bg-muted/50 p-3 text-sm">
                {guidance(s)}
              </p>
            )}
            {s.enabled && s.provider_supported && !s.model_has_price && (
              <p role="note" className="rounded-lg border bg-muted/50 p-3 text-sm">
                No price is on record for the model “{s.model}”, so requests are blocked until a
                known model ({s.known_models.join(', ')}) is configured.
              </p>
            )}

            <div className="flex flex-wrap items-center gap-3">
              <Button onClick={() => test.mutate()} disabled={!canTest || test.isPending}>
                {test.isPending ? <Loader2 className="animate-spin" /> : <Plug />}
                {test.isPending ? 'Testing…' : 'Test connection'}
              </Button>
              <span className="text-xs text-muted-foreground">
                Sends one tiny request (a few tokens, counted in usage). Only runs when you click.
              </span>
            </div>
            {test.isError && (
              <p role="alert" className="flex items-center gap-2 text-sm text-destructive">
                <XCircle className="size-4" /> {test.error.message}
              </p>
            )}
            {test.data && (
              <p
                role="status"
                className={`flex items-center gap-2 text-sm ${test.data.ok ? 'text-success' : 'text-destructive'}`}
              >
                {test.data.ok ? (
                  <CheckCircle2 className="size-4" />
                ) : (
                  <XCircle className="size-4" />
                )}
                {test.data.message}
                {test.data.ok && test.data.latency_ms != null && ` (${test.data.latency_ms} ms)`}
              </p>
            )}
          </>
        )}

        <section aria-label="AI usage this month" className="space-y-3">
          <h3 className="text-sm font-semibold">Usage this month</h3>
          {usage.isPending && <Skeleton className="h-16 w-full" />}
          {usage.isError && (
            <ErrorState
              title="Could not load usage"
              message={usage.error.message}
              onRetry={() => void usage.refetch()}
            />
          )}
          {usage.data && (
            <>
              <dl className="grid gap-4 text-sm sm:grid-cols-2 lg:grid-cols-4">
                <div>
                  <dt className="text-muted-foreground">Requests</dt>
                  <dd className="mt-1 font-medium">
                    {nf.format(usage.data.totals.total_requests)}
                  </dd>
                  <dd className="text-xs text-muted-foreground">
                    {usage.data.totals.failed_requests} failed ·{' '}
                    {usage.data.totals.blocked_requests} blocked
                  </dd>
                </div>
                <div>
                  <dt className="text-muted-foreground">Input tokens</dt>
                  <dd className="mt-1 font-medium">{nf.format(usage.data.totals.prompt_tokens)}</dd>
                </div>
                <div>
                  <dt className="text-muted-foreground">Output tokens</dt>
                  <dd className="mt-1 font-medium">
                    {nf.format(usage.data.totals.completion_tokens)}
                  </dd>
                </div>
                <div>
                  <dt className="text-muted-foreground">Estimated spend / budget</dt>
                  <dd className="mt-1 font-medium">
                    {usd(usage.data.budget.spent_usd)} of{' '}
                    {usd(usage.data.budget.monthly_budget_usd)}
                  </dd>
                  <dd className="text-xs text-muted-foreground">
                    Today: {usage.data.daily.used} of {usage.data.daily.limit} requests
                  </dd>
                </div>
              </dl>
              {usage.data.budget.percent_used != null && (
                <div
                  role="progressbar"
                  aria-label="Monthly budget used"
                  aria-valuemin={0}
                  aria-valuemax={100}
                  aria-valuenow={Math.min(100, Math.round(usage.data.budget.percent_used))}
                  className="h-2 w-full overflow-hidden rounded-full bg-muted"
                >
                  <div
                    className="h-full bg-primary"
                    style={{ width: `${Math.min(100, usage.data.budget.percent_used)}%` }}
                  />
                </div>
              )}
              <p className="text-xs text-muted-foreground">{usage.data.note}</p>
            </>
          )}
        </section>

        <section aria-label="AI request history" className="space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h3 className="text-sm font-semibold">Recent requests</h3>
            <div className="flex gap-2" role="group" aria-label="History filter">
              {(['', 'error'] as const).map((f) => (
                <Button
                  key={f || 'all'}
                  size="sm"
                  variant={historyFilter === f ? 'default' : 'outline'}
                  aria-pressed={historyFilter === f}
                  onClick={() => {
                    setHistoryFilter(f)
                    setPage(1)
                  }}
                >
                  {f ? 'Errors only' : 'All'}
                </Button>
              ))}
            </div>
          </div>
          {history.isPending && <Skeleton className="h-24 w-full" />}
          {history.isError && (
            <ErrorState
              title="Could not load history"
              message={history.error.message}
              onRetry={() => void history.refetch()}
            />
          )}
          {history.data && history.data.items.length === 0 && (
            <EmptyState
              icon={ScrollText}
              title={historyFilter ? 'No errors recorded' : 'No AI requests yet'}
              description="Requests appear here with their token counts and estimated cost. Prompts and responses are never stored."
            />
          )}
          {history.data && history.data.items.length > 0 && (
            <>
              <div className="overflow-x-auto">
                <Table>
                  <TableHeader>
                    <TableRow>
                      <TableHead>When</TableHead>
                      <TableHead>Type</TableHead>
                      <TableHead>Model</TableHead>
                      <TableHead>Status</TableHead>
                      <TableHead className="text-right">Tokens in / out</TableHead>
                      <TableHead className="text-right">Est. cost</TableHead>
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {history.data.items.map((r) => (
                      <TableRow key={r.id}>
                        <TableCell>{when(r.created_at)}</TableCell>
                        <TableCell>{r.request_type}</TableCell>
                        <TableCell>{r.model}</TableCell>
                        <TableCell>
                          <Badge variant={r.status === 'success' ? 'success' : 'warning'}>
                            {r.status}
                          </Badge>
                          {r.error_message && (
                            <span className="mt-1 block text-xs text-muted-foreground">
                              {r.error_message}
                            </span>
                          )}
                        </TableCell>
                        <TableCell className="text-right">
                          {r.usage_reported
                            ? `${nf.format(r.prompt_tokens ?? 0)} / ${nf.format(r.completion_tokens ?? 0)}`
                            : 'not reported'}
                        </TableCell>
                        <TableCell className="text-right">{usd(r.estimated_cost_usd)}</TableCell>
                      </TableRow>
                    ))}
                  </TableBody>
                </Table>
              </div>
              <div className="flex items-center justify-between text-xs text-muted-foreground">
                <span>
                  Page {history.data.page} of{' '}
                  {Math.max(1, Math.ceil(history.data.total / history.data.page_size))} ·{' '}
                  {history.data.total} total
                </span>
                <div className="flex gap-2">
                  <Button
                    size="sm"
                    variant="outline"
                    disabled={page <= 1}
                    onClick={() => setPage((p) => p - 1)}
                  >
                    Previous
                  </Button>
                  <Button
                    size="sm"
                    variant="outline"
                    disabled={page * history.data.page_size >= history.data.total}
                    onClick={() => setPage((p) => p + 1)}
                  >
                    Next
                  </Button>
                </div>
              </div>
            </>
          )}
        </section>
      </CardContent>
    </Card>
  )
}
