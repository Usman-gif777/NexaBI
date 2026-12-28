import { useMemo, useState, type FormEvent } from 'react'
import { BarChart3, Eye, Lock, ShieldAlert } from 'lucide-react'
import { ErrorState } from '@/components/common/error-state'
import { ThemeSwitcher } from '@/components/layout/theme-switcher'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Skeleton } from '@/components/ui/skeleton'
import { DashboardCanvas } from '@/features/dashboards/builder/dashboard-canvas'
import type { DraftWidget } from '@/features/dashboards/builder/editor-state'
import { summarize } from '@/features/dashboards/builder/filter-utils'
import type { DashboardWidgetModel, TableQuery, WidgetResult } from '@/features/dashboards/types'
import { WidgetContent, WidgetError, WidgetSkeleton } from '@/features/dashboards/widgets'
import {
  usePublicDashboard,
  usePublicResults,
  usePublicTable,
  type PublicDashboard,
  type PublicFilter,
  type PublicPage,
} from '@/features/sharing/public-api'
import { ApiError } from '@/lib/api-client'
import { APP_NAME } from '@/lib/config'
import { cn } from '@/lib/utils'

const TERMINAL: Record<string, { title: string; message: string }> = {
  link_invalid: {
    title: 'This link is not valid',
    message: 'Check that the whole address was copied, or ask the owner for a new link.',
  },
  link_revoked: {
    title: 'This link has been revoked',
    message: 'The owner turned this link off. Ask them for a new one if you still need access.',
  },
  link_expired: {
    title: 'This link has expired',
    message: 'Ask the owner for a new link.',
  },
  link_disabled: {
    title: 'This link is paused',
    message: 'The owner has paused sharing for now. Try again later or ask them.',
  },
  rate_limited: {
    title: 'Too many attempts',
    message: 'Please wait a minute and try again.',
  },
}

/** Public, read-only dashboard opened with a link token. It never calls a signed-in endpoint. */
export function PublicViewer({ token }: { token: string }) {
  const [password, setPassword] = useState<string | null>(null)
  const dash = usePublicDashboard(token, password)

  if (dash.isPending)
    return (
      <Shell>
        <Skeleton className="h-64" aria-label="Loading dashboard" />
      </Shell>
    )
  if (dash.isError) {
    const e = dash.error
    const code = e instanceof ApiError ? e.code : 'network_error'
    if (code === 'link_password_required' || code === 'link_password_invalid')
      return (
        <Shell>
          <PasswordPrompt wrong={code === 'link_password_invalid'} onSubmit={setPassword} />
        </Shell>
      )
    const t = TERMINAL[code]
    return (
      <Shell>
        <div role="alert" className="mx-auto max-w-md space-y-2 py-16 text-center">
          <ShieldAlert className="mx-auto size-8 text-muted-foreground" />
          <h1 className="text-xl font-semibold">{t?.title ?? 'Could not open this dashboard'}</h1>
          <p className="text-sm text-muted-foreground">
            {t?.message ?? 'Something went wrong. Please try again.'}
          </p>
          {!t && (
            <Button variant="outline" size="sm" onClick={() => void dash.refetch()}>
              Try again
            </Button>
          )}
        </div>
      </Shell>
    )
  }
  return (
    <Shell>
      <Board key={token} token={token} password={password} dash={dash.data} />
    </Shell>
  )
}

function Shell({ children }: { children: React.ReactNode }) {
  return (
    <div className="min-h-screen bg-background text-foreground">
      <header className="flex h-14 items-center gap-3 border-b bg-card px-4 sm:px-6">
        <BarChart3 className="size-5 text-primary" />
        <span className="font-semibold">{APP_NAME}</span>
        <span className="ml-1 inline-flex items-center gap-1 rounded-full bg-secondary px-2 py-0.5 text-xs text-secondary-foreground">
          <Eye className="size-3" /> Read-only
        </span>
        <div className="ml-auto">
          <ThemeSwitcher />
        </div>
      </header>
      <main className="mx-auto max-w-[1400px] space-y-4 px-4 py-6 sm:px-6">{children}</main>
    </div>
  )
}

function PasswordPrompt({ wrong, onSubmit }: { wrong: boolean; onSubmit: (p: string) => void }) {
  const [value, setValue] = useState('')
  const submit = (e: FormEvent) => {
    e.preventDefault()
    if (value) onSubmit(value)
  }
  return (
    <form
      onSubmit={submit}
      aria-label="Open protected dashboard"
      className="mx-auto max-w-sm space-y-4 rounded-xl border bg-card p-6 shadow-card"
    >
      <div className="flex items-center gap-2">
        <Lock className="size-5" />
        <h1 className="text-lg font-semibold">This dashboard is password protected</h1>
      </div>
      <div className="space-y-1.5">
        <Label htmlFor="share-pw">Password</Label>
        <Input
          id="share-pw"
          type="password"
          value={value}
          onChange={(e) => setValue(e.target.value)}
          autoComplete="off"
          required
        />
      </div>
      {wrong && (
        <p role="alert" className="text-sm text-destructive">
          That password is not correct.
        </p>
      )}
      <Button type="submit" className="w-full">
        Open dashboard
      </Button>
    </form>
  )
}

function Board({
  token,
  password,
  dash,
}: {
  token: string
  password: string | null
  dash: PublicDashboard
}) {
  const [pageId, setPageId] = useState(dash.pages[0]?.id ?? null)
  const page: PublicPage | undefined = dash.pages.find((p) => p.id === pageId) ?? dash.pages[0]
  const results = usePublicResults(token, password, page?.id ?? null, Boolean(page))
  const [tables, setTables] = useState<Record<string, TableQuery>>({})
  const byId = useMemo(
    () => new Map((results.data?.widgets ?? []).map((w) => [w.widget_id, w])),
    [results.data],
  )
  const widgets: DraftWidget[] = useMemo(
    () =>
      (page?.widgets ?? []).map((w) => ({
        id: w.id,
        title: w.title,
        description: w.description,
        visualization_type: w.visualization_type,
        source_worksheet_id: null,
        source_definition: {} as DraftWidget['source_definition'],
        configuration: w.configuration,
        layout: w.layout_configuration,
      })),
    [page],
  )
  const filters = dash.filters.filter(
    (f) =>
      f.default_value &&
      (f.scope === 'dashboard' ||
        (f.scope === 'page' && f.page_id === page?.id) ||
        (f.scope === 'widget' && page?.widgets.some((w) => w.id === f.widget_id))),
  )

  if (!page) return <ErrorState title="Nothing to show" message="This dashboard has no pages." />
  return (
    <>
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">{dash.name}</h1>
        {dash.description && <p className="text-sm text-muted-foreground">{dash.description}</p>}
        <p className="mt-1 text-xs text-muted-foreground">
          {dash.last_refreshed_at
            ? `Data last refreshed ${new Date(dash.last_refreshed_at).toLocaleString()}.`
            : 'Data refresh time unknown.'}
          {dash.link_expires_at
            ? ` This link expires ${new Date(dash.link_expires_at).toLocaleString()}.`
            : ''}
        </p>
      </div>
      {dash.pages.length > 1 && (
        <div role="tablist" aria-label="Pages" className="flex flex-wrap gap-1 border-b">
          {dash.pages.map((p) => (
            <button
              key={p.id}
              type="button"
              role="tab"
              aria-selected={p.id === page.id}
              onClick={() => setPageId(p.id)}
              className={cn(
                '-mb-px border-b-2 px-3 py-2 text-sm',
                p.id === page.id
                  ? 'border-primary font-medium'
                  : 'border-transparent text-muted-foreground hover:text-foreground',
              )}
            >
              {p.name}
            </button>
          ))}
        </div>
      )}
      <SavedFilters filters={filters} />
      {results.isError && (
        <ErrorState
          title="Could not load the data"
          message={results.error.message}
          onRetry={() => void results.refetch()}
        />
      )}
      <DashboardCanvas
        widgets={widgets}
        editing={false}
        onLayoutCommit={() => undefined}
        renderWidget={(w) => (
          <PublicWidgetCard
            token={token}
            password={password}
            widget={w}
            base={byId.get(w.id)}
            loading={results.isPending}
            tableQuery={tables[w.id]}
            onTableQuery={(id, q) => setTables((t) => ({ ...t, [id]: q }))}
          />
        )}
      />
    </>
  )
}

function SavedFilters({ filters }: { filters: PublicFilter[] }) {
  if (filters.length === 0) return null
  return (
    <div
      data-testid="public-filters"
      className="flex flex-wrap items-center gap-2 rounded-xl border bg-card p-3 text-sm"
    >
      <span className="font-medium">Filters applied by the owner:</span>
      {filters.map((f) => (
        <span key={f.id} className="rounded-full bg-secondary px-2 py-0.5 text-xs">
          {f.title}: {summarize(f.filter_type, f.default_value ?? {})}
        </span>
      ))}
    </div>
  )
}

function PublicWidgetCard({
  token,
  password,
  widget: w,
  base,
  loading,
  tableQuery,
  onTableQuery,
}: {
  token: string
  password: string | null
  widget: DraftWidget
  base: WidgetResult | undefined
  loading: boolean
  tableQuery: TableQuery | undefined
  onTableQuery: (id: string, q: TableQuery) => void
}) {
  const paged = usePublicTable(token, password, w.id, tableQuery)
  const result = tableQuery && paged.data ? paged.data : base
  const failed = result?.status === 'error' || result?.status === 'unavailable'
  const applied = (result?.applied_filters ?? []).filter((f) => f.applied)
  const model = { ...w, source_worksheet_id: '' } as unknown as Pick<
    DashboardWidgetModel,
    'id' | 'title' | 'description' | 'visualization_type' | 'configuration' | 'source_worksheet_id'
  >
  return (
    <section
      aria-label={w.title}
      data-testid="public-widget"
      className="flex h-full min-h-0 flex-col rounded-xl border bg-card p-3 shadow-card"
    >
      <h2 className="mb-2 truncate text-sm font-medium" title={w.description || w.title}>
        {w.title}
      </h2>
      {applied.length > 0 && (
        <p className="mb-1 text-[11px] text-muted-foreground">
          Filtered: {applied.map((f) => f.description).join('; ')}
        </p>
      )}
      <div className="min-h-0 flex-1">
        {!result && loading ? (
          <WidgetSkeleton title={w.title} />
        ) : !result ? (
          <p className="text-sm text-muted-foreground">No data available.</p>
        ) : failed ? (
          <WidgetError result={result} />
        ) : (
          <WidgetContent
            model={model}
            result={result}
            tableQuery={tableQuery}
            onTableQuery={onTableQuery}
            loading={paged.isFetching}
          />
        )}
      </div>
    </section>
  )
}
