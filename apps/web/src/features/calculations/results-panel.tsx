import { AlertTriangle, Calculator } from 'lucide-react'
import { EmptyState } from '@/components/common/empty-state'
import { ErrorState } from '@/components/common/error-state'
import { Badge } from '@/components/ui/badge'
import { Skeleton } from '@/components/ui/skeleton'
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@/components/ui/table'
import type {
  AggregationResult,
  AnyResult,
  GroupRow,
  Counts,
  PeriodComparison,
  ResultStatus,
  Trace,
  Warning,
} from '@/features/calculations/types'

export interface ResultState {
  pending: boolean
  error: string | null
  result: AnyResult | null
}

const STATUS: Record<
  ResultStatus,
  { label: string; variant: 'success' | 'warning' | 'secondary' }
> = {
  ok: { label: 'OK', variant: 'success' },
  warning: { label: 'Warnings', variant: 'warning' },
  no_data: { label: 'No data', variant: 'secondary' },
  undefined: { label: 'Undefined', variant: 'warning' },
}

function CountsList({ counts }: { counts: Counts }) {
  const rows: [string, number][] = [
    ['Total records', counts.total_records],
    ['In scope (after filters)', counts.records_in_scope],
    ['Filtered out', counts.filtered_out],
    ['With a value', counts.records_with_value],
    ['Excluded (empty)', counts.records_excluded],
  ]
  return (
    <dl className="grid grid-cols-2 gap-x-6 gap-y-1 text-sm sm:grid-cols-3">
      {rows.map(([k, v]) => (
        <div key={k} className="flex justify-between gap-3 border-b py-1">
          <dt className="text-muted-foreground">{k}</dt>
          <dd className="font-medium tabular-nums">{v.toLocaleString()}</dd>
        </div>
      ))}
    </dl>
  )
}

function Warnings({ items }: { items: Warning[] }) {
  if (!items.length) return null
  return (
    <ul className="space-y-1.5" aria-label="Warnings">
      {items.map((w) => (
        <li
          key={w.code + w.message}
          className="flex items-start gap-2 rounded-md border border-warning/40 bg-warning/10 px-3 py-2 text-sm"
        >
          <AlertTriangle className="mt-0.5 size-4 shrink-0" />
          <span>{w.message}</span>
        </li>
      ))}
    </ul>
  )
}

function TraceBlock({ trace }: { trace: Trace }) {
  return (
    <details className="rounded-md border px-3 py-2 text-sm">
      <summary className="cursor-pointer font-medium">How this was calculated</summary>
      <dl className="mt-2 space-y-1.5">
        <Row k="Formula" v={trace.formula} mono />
        <Row
          k="Worksheet"
          v={`${trace.worksheet_name} (${trace.data_source_filename ?? 'file'})`}
        />
        <Row
          k="Fields"
          v={trace.source_fields.map((f) => `${f.name} (${f.type})`).join(', ') || '—'}
        />
        <Row k="Filters" v={trace.filters.description ?? 'None'} />
        <Row k="Rounding" v={trace.rounding} />
        <Row
          k="Engine"
          v={`v${trace.engine_version} · ${new Date(trace.calculated_at).toLocaleString()}`}
        />
      </dl>
    </details>
  )
}

function Row({ k, v, mono }: { k: string; v: string; mono?: boolean }) {
  return (
    <div className="grid gap-1 sm:grid-cols-[8rem_1fr]">
      <dt className="text-muted-foreground">{k}</dt>
      <dd className={mono ? 'font-mono text-xs break-words' : 'break-words'}>{v}</dd>
    </div>
  )
}

function Headline({ text }: { text: string | null | undefined }) {
  return (
    <p className="text-3xl font-semibold tabular-nums" data-testid="result-value">
      {text ?? 'No value'}
    </p>
  )
}

function Body({ result }: { result: AnyResult }) {
  const d = result.data
  const status = STATUS[d.status]
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-3">
        <h3 className="text-sm font-semibold">{result.label}</h3>
        <Badge variant={status.variant}>{status.label}</Badge>
      </div>
      {result.kind === 'aggregation' && (
        <>
          <Headline text={result.data.display} />
          {result.data.groups && <GroupsTable data={result.data} groups={result.data.groups} />}
        </>
      )}
      {result.kind === 'kpi' && (
        <>
          <Headline text={result.data.display} />
          {result.data.message && (
            <p className="text-sm text-muted-foreground">{result.data.message}</p>
          )}
          {(result.data.numerator != null || result.data.denominator != null) && (
            <p className="text-sm text-muted-foreground">
              Numerator {result.data.numerator ?? '—'} · Denominator{' '}
              {result.data.denominator ?? '—'}
            </p>
          )}
          {result.data.comparison && <Comparison c={result.data.comparison} />}
        </>
      )}
      {result.kind === 'comparison' && <Comparison c={result.data} />}
      <CountsList counts={d.counts} />
      <Warnings items={d.warnings} />
      <TraceBlock trace={d.trace} />
    </div>
  )
}

function GroupsTable({ data, groups }: { data: AggregationResult; groups: GroupRow[] }) {
  return (
    <div className="rounded-md border">
      <Table>
        <TableHeader>
          <TableRow>
            <TableHead>Group</TableHead>
            <TableHead className="text-right">Value</TableHead>
            <TableHead className="text-right">Records</TableHead>
            <TableHead className="text-right">Excluded</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {groups.map((g) => (
            <TableRow key={`${g.key}-${g.is_empty}`}>
              <TableCell>{g.is_empty ? '(empty)' : g.key}</TableCell>
              <TableCell className="text-right tabular-nums">{g.display ?? '—'}</TableCell>
              <TableCell className="text-right tabular-nums">{g.records}</TableCell>
              <TableCell className="text-right tabular-nums">{g.records_excluded}</TableCell>
            </TableRow>
          ))}
        </TableBody>
      </Table>
      {data.groups_truncated && (
        <p className="px-3 py-2 text-sm text-muted-foreground">
          Showing {groups.length} of {data.total_groups} groups.
        </p>
      )}
    </div>
  )
}

function Comparison({ c }: { c: PeriodComparison }) {
  return (
    <div className="space-y-2">
      <div className="grid gap-3 sm:grid-cols-2">
        {[c.current, c.previous].map((p, i) => (
          <div key={p.label} className="rounded-md border p-3">
            <p className="text-xs text-muted-foreground uppercase">
              {i === 0 ? 'Current' : 'Previous'} · {p.label}
            </p>
            <p className="text-xl font-semibold tabular-nums">{p.display ?? 'No data'}</p>
            <p className="text-xs text-muted-foreground">
              {p.start} → {p.end} · {p.records} records
            </p>
          </div>
        ))}
      </div>
      <p className="text-sm">
        Difference <strong>{c.difference ?? '—'}</strong> · Change{' '}
        <strong>{c.percentage_change != null ? `${c.percentage_change}%` : '—'}</strong>
      </p>
      {c.message && <p className="text-sm text-muted-foreground">{c.message}</p>}
    </div>
  )
}

export function ResultsPanel({ state }: { state: ResultState }) {
  return (
    <section
      aria-label="Results"
      aria-live="polite"
      className="rounded-xl border bg-card p-4 shadow-card"
    >
      <h2 className="mb-3 text-base font-semibold">Results</h2>
      {state.pending && <Skeleton className="h-32 w-full" aria-label="Calculating" />}
      {!state.pending && state.error && (
        <ErrorState title="Calculation failed" message={state.error} />
      )}
      {!state.pending && !state.error && !state.result && (
        <EmptyState
          icon={Calculator}
          title="No result yet"
          description="Build an aggregation or KPI and run it. The calculation is performed by the engine on your worksheet data."
        />
      )}
      {!state.pending && !state.error && state.result && <Body result={state.result} />}
    </section>
  )
}
