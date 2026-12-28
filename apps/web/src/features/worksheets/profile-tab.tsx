import { useState } from 'react'
import { AlertTriangle, Info } from 'lucide-react'
import { ErrorState } from '@/components/common/error-state'
import { Badge } from '@/components/ui/badge'
import { Card, CardContent } from '@/components/ui/card'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { Skeleton } from '@/components/ui/skeleton'
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@/components/ui/table'
import { useColumnProfile, useWorksheetProfile } from '@/features/worksheets/api'
import { formatNumber, formatPct, typeLabel } from '@/features/worksheets/format'
import type { ColumnProfile } from '@/features/worksheets/types'

function Stat({ label, value, hint }: { label: string; value: string; hint?: string }) {
  return (
    <Card>
      <CardContent className="p-4">
        <p className="text-xs text-muted-foreground">{label}</p>
        <p className="mt-1 text-xl font-semibold tabular-nums">{value}</p>
        {hint && <p className="mt-1 text-xs text-muted-foreground">{hint}</p>}
      </CardContent>
    </Card>
  )
}

function range(c: ColumnProfile): string {
  if (c.earliest || c.latest)
    return `${c.earliest?.slice(0, 10) ?? '—'} → ${c.latest?.slice(0, 10) ?? '—'}`
  if (c.min_value !== null || c.max_value !== null)
    return `${formatNumber(c.min_value)} → ${formatNumber(c.max_value)}`
  return '—'
}

export function ProfileTab({ worksheetId }: { worksheetId: string }) {
  const { data, isPending, isError, error, refetch } = useWorksheetProfile(worksheetId)
  const [columnId, setColumnId] = useState<string | null>(null)

  if (isPending) return <Skeleton className="h-64 w-full" aria-label="Loading profile" />
  if (isError) return <ErrorState message={error.message} onRetry={() => void refetch()} />

  return (
    <div className="space-y-6">
      <p className="text-sm text-muted-foreground">
        Statistics are exact for the {data.total_rows.toLocaleString()} analysed data rows
        {data.is_truncated
          ? ' (the worksheet is larger than the processing limit, so they do not cover all of it)'
          : ''}
        . Nothing has been cleaned, removed or filled in.
      </p>
      <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
        <Stat label="Data rows" value={data.total_rows.toLocaleString()} />
        <Stat label="Columns" value={data.total_columns.toLocaleString()} />
        <Stat
          label="Completeness"
          value={formatPct(data.completeness_pct)}
          hint={`${data.missing_cells.toLocaleString()} empty cells`}
        />
        <Stat
          label="Duplicate rows"
          value={data.duplicate_rows.toLocaleString()}
          hint="Repeats of an earlier row"
        />
        <Stat label="Empty rows" value={data.empty_rows.toLocaleString()} />
        <Stat label="Empty columns" value={data.empty_columns.toLocaleString()} />
        <Stat
          label="Formula cells"
          value={data.formula_cells.toLocaleString()}
          hint={`${data.uncached_formula_cells} without stored result`}
        />
        <Stat label="Error cells" value={data.error_cells.toLocaleString()} />
      </div>

      <section aria-labelledby="quality-heading" className="space-y-2">
        <h3 id="quality-heading" className="text-sm font-semibold">
          Data quality observations
        </h3>
        {data.quality_indicators.length === 0 ? (
          <p className="text-sm text-muted-foreground">No issues were observed.</p>
        ) : (
          <ul className="space-y-2">
            {data.quality_indicators.map((q, i) => (
              <li
                key={`${q.code}-${i}`}
                className="flex items-start gap-2 rounded-md border px-3 py-2 text-sm"
              >
                {q.severity === 'warning' ? (
                  <AlertTriangle className="mt-0.5 size-4 shrink-0 text-warning" />
                ) : (
                  <Info className="mt-0.5 size-4 shrink-0 text-muted-foreground" />
                )}
                <span>{q.message}</span>
              </li>
            ))}
          </ul>
        )}
      </section>

      <section aria-labelledby="columns-heading" className="space-y-2">
        <h3 id="columns-heading" className="text-sm font-semibold">
          Column statistics
        </h3>
        <div className="overflow-x-auto rounded-lg border">
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Column</TableHead>
                <TableHead>Type</TableHead>
                <TableHead className="text-right">Non-empty</TableHead>
                <TableHead className="text-right">Empty %</TableHead>
                <TableHead className="text-right">Distinct</TableHead>
                <TableHead>Range</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {data.columns.map((c) => (
                <TableRow key={c.column_id}>
                  <TableCell>
                    <button
                      type="button"
                      onClick={() => setColumnId(c.column_id)}
                      className="font-medium hover:text-primary hover:underline"
                    >
                      {c.display_name}
                    </button>
                  </TableCell>
                  <TableCell>
                    <Badge variant={c.inferred_type === 'mixed' ? 'warning' : 'secondary'}>
                      {typeLabel(c.inferred_type)}
                    </Badge>
                  </TableCell>
                  <TableCell className="text-right tabular-nums">
                    {c.non_empty_count.toLocaleString()}
                  </TableCell>
                  <TableCell className="text-right tabular-nums">{formatPct(c.null_pct)}</TableCell>
                  <TableCell className="text-right tabular-nums">
                    {c.distinct_count.toLocaleString()}
                  </TableCell>
                  <TableCell className="text-muted-foreground">{range(c)}</TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </div>
      </section>

      <ColumnDialog
        worksheetId={worksheetId}
        columnId={columnId}
        onClose={() => setColumnId(null)}
      />
    </div>
  )
}

function ColumnDialog({
  worksheetId,
  columnId,
  onClose,
}: {
  worksheetId: string
  columnId: string | null
  onClose: () => void
}) {
  const { data, isPending, isError, error } = useColumnProfile(worksheetId, columnId)
  const add = (data?.additional_statistics ?? {}) as Record<string, unknown>
  const top = (add.top_values as { value: unknown; count: number }[] | undefined) ?? []
  const rows: [string, string][] = data
    ? [
        ['Type', typeLabel(data.inferred_type)],
        ['Non-empty values', data.non_empty_count.toLocaleString()],
        ['Empty values', `${data.empty_count.toLocaleString()} (${formatPct(data.null_pct)})`],
        ['Distinct values', data.distinct_count.toLocaleString()],
        ['Repeated values', data.duplicate_values.toLocaleString()],
        ...(data.min_value !== null
          ? ([
              ['Minimum', formatNumber(data.min_value, 4)],
              ['Maximum', formatNumber(data.max_value, 4)],
              ['Mean', formatNumber(data.mean_value, 4)],
              ['Median', formatNumber(data.median_value, 4)],
              ['Sum', formatNumber(data.sum_value, 4)],
            ] as [string, string][])
          : []),
        ...(data.earliest
          ? ([
              ['Earliest', data.earliest.slice(0, 19).replace('T', ' ')],
              ['Latest', (data.latest ?? '').slice(0, 19).replace('T', ' ')],
            ] as [string, string][])
          : []),
        ...(add.true_count !== undefined
          ? ([
              ['True', String(add.true_count)],
              ['False', String(add.false_count)],
            ] as [string, string][])
          : []),
        ...(add.min_length !== undefined
          ? ([
              ['Shortest text', `${add.min_length} chars`],
              ['Longest text', `${add.max_length} chars`],
            ] as [string, string][])
          : []),
      ]
    : []
  return (
    <Dialog open={columnId !== null} onOpenChange={(o) => !o && onClose()}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{data?.display_name ?? 'Column'}</DialogTitle>
          <DialogDescription>Column statistics</DialogDescription>
        </DialogHeader>
        {isPending && <Skeleton className="h-40 w-full" />}
        {isError && (
          <p role="alert" className="text-sm text-destructive">
            {error.message}
          </p>
        )}
        {data && (
          <div className="space-y-4">
            <dl className="grid grid-cols-2 gap-x-4 gap-y-2 text-sm">
              {rows.map(([k, v]) => (
                <div key={k} className="contents">
                  <dt className="text-muted-foreground">{k}</dt>
                  <dd className="text-right font-medium tabular-nums">{v}</dd>
                </div>
              ))}
            </dl>
            {top.length > 0 && (
              <div>
                <p className="mb-1 text-sm font-semibold">Most frequent values</p>
                <ul className="space-y-1 text-sm">
                  {top.map((t, i) => (
                    <li key={i} className="flex justify-between gap-4">
                      <span className="truncate">{String(t.value)}</span>
                      <span className="text-muted-foreground tabular-nums">{t.count}</span>
                    </li>
                  ))}
                </ul>
              </div>
            )}
            {data.sample_values.length > 0 && (
              <p className="text-sm text-muted-foreground">
                Sample: {data.sample_values.map(String).join(', ')}
              </p>
            )}
          </div>
        )}
      </DialogContent>
    </Dialog>
  )
}
