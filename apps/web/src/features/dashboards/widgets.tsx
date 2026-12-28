import { useMemo, useState } from 'react'
import { AlertTriangle, ArrowDown, ArrowUp, ChevronLeft, ChevronRight } from 'lucide-react'
import { Button } from '@/components/ui/button'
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
  buildCartesian,
  buildPie,
  buildScatter,
  categoryFromLabel,
  categoryLabel,
} from '@/features/dashboards/chart-options'
import { useChartTheme } from '@/features/dashboards/chart-theme'
import { EChart } from '@/features/dashboards/echart'
import type {
  DashboardWidgetModel,
  TableQuery,
  Visualization,
  WidgetResult,
} from '@/features/dashboards/types'
import { VIZ_LABELS } from '@/features/dashboards/types'
import { cn } from '@/lib/utils'

export interface WidgetProps {
  model: Pick<
    DashboardWidgetModel,
    'id' | 'title' | 'description' | 'visualization_type' | 'configuration' | 'source_worksheet_id'
  >
  result: WidgetResult
  /** Categories currently selected (cross-filter) in this widget; they are highlighted. */
  selected?: (string | null)[]
  onSelectCategory?: (
    widgetId: string,
    field: string,
    fieldName: string,
    value: string | null,
  ) => void
  /** Table paging/sorting is controlled by the dashboard so the server computes each page. */
  tableQuery?: TableQuery
  onTableQuery?: (widgetId: string, q: TableQuery) => void
  loading?: boolean
}

// ------------------------------------------------------------------ KPI ----------------------
export function KPIWidget({ result }: Pick<WidgetProps, 'result'>) {
  const k = result.kpi
  if (!k) return null
  const cmp = k.comparison as {
    difference?: string | null
    percentage_change?: string | null
    previous?: { label?: string; display?: string | null }
    current?: { label?: string }
  } | null
  return (
    <div className="flex h-full flex-col justify-center gap-1" data-testid="kpi-widget">
      <p
        className={cn(
          'text-3xl font-semibold tracking-tight tabular-nums',
          k.value === null && 'text-muted-foreground',
        )}
        aria-label={`${result.title}: ${k.display ?? 'no value'}`}
      >
        {k.display ?? '—'}
      </p>
      {k.value === null && (
        <p className="text-xs text-muted-foreground">
          {k.message ?? 'No value could be calculated.'}
        </p>
      )}
      {cmp?.previous && (
        <p className="text-xs text-muted-foreground">
          vs {cmp.previous.label ?? 'previous period'}: {cmp.previous.display ?? 'no value'}
          {cmp.percentage_change ? ` (${cmp.percentage_change}%)` : ''}
        </p>
      )}
    </div>
  )
}

// ------------------------------------------------------------------ charts -------------------
function useChartProps(p: WidgetProps) {
  const theme = useChartTheme()
  const cfg = p.model.configuration
  return { theme, cfg }
}

function CategoryChart({ p, viz }: { p: WidgetProps; viz: Visualization }) {
  const { theme, cfg } = useChartProps(p)
  const data = p.result.chart
  const option = useMemo(() => {
    if (!data) return null
    if (viz === 'pie' || viz === 'donut')
      return buildPie(viz === 'donut', data, cfg, theme, p.selected)
    return buildCartesian(
      viz as 'bar' | 'horizontal_bar' | 'line' | 'area',
      data,
      cfg,
      theme,
      p.selected,
    )
  }, [data, viz, cfg, theme, p.selected])
  if (!data || !option) return null
  const canFilter = data.filterable && p.model.source_worksheet_id && p.onSelectCategory
  const active = p.selected && p.selected.length > 0 ? p.selected : null
  return (
    <div className="flex h-full min-h-0 flex-col gap-1">
      {active && (
        <p className="text-xs text-muted-foreground">
          Filtering the dashboard by <b>{data.dimension_name}</b> ={' '}
          {active.map((v) => v ?? EMPTY).join(', ')}
        </p>
      )}
      <div className="min-h-0 flex-1">
        <EChart
          option={option}
          ariaLabel={`${VIZ_LABELS[viz]}: ${p.result.title}`}
          onCategoryClick={
            canFilter
              ? (name) =>
                  p.onSelectCategory?.(
                    p.model.id,
                    data.dimension_id,
                    data.dimension_name,
                    categoryFromLabel(name),
                  )
              : undefined
          }
        />
      </div>
      {data.truncated && (
        <p className="text-xs text-foreground" role="note">
          Showing {data.shown_categories} of {data.total_categories} categories (the limit set for
          this chart).
        </p>
      )}
      <ChartDataSummary categories={data.categories} />
    </div>
  )
}

const EMPTY = '(empty)'

/** Screen-reader friendly data listing: exact values in text, not only in the picture. */
function ChartDataSummary({ categories }: { categories: (string | null)[] }) {
  return <span className="sr-only">{categories.map(categoryLabel).join(', ')}</span>
}

export const BarChartWidget = (p: WidgetProps) => (
  <CategoryChart p={p} viz={p.model.visualization_type} />
)
export const LineChartWidget = (p: WidgetProps) => <CategoryChart p={p} viz="line" />
export const AreaChartWidget = (p: WidgetProps) => <CategoryChart p={p} viz="area" />
export const PieChartWidget = (p: WidgetProps) => <CategoryChart p={p} viz="pie" />
export const DonutChartWidget = (p: WidgetProps) => <CategoryChart p={p} viz="donut" />

export function ScatterChartWidget(p: WidgetProps) {
  const { theme, cfg } = useChartProps(p)
  const data = p.result.scatter
  const option = useMemo(() => (data ? buildScatter(data, cfg, theme) : null), [data, cfg, theme])
  if (!data || !option) return null
  return (
    <div className="flex h-full min-h-0 flex-col gap-1">
      <div className="min-h-0 flex-1">
        <EChart option={option} ariaLabel={`Scatter plot: ${p.result.title}`} />
      </div>
      {data.truncated && (
        <p className="text-xs text-foreground" role="note">
          Showing {data.shown_points} of {data.total_points} points.
        </p>
      )}
    </div>
  )
}

// ------------------------------------------------------------------ table --------------------
export function DataTableWidget(p: WidgetProps) {
  const [local, setLocal] = useState<TableQuery>({ page: 1, sort: null, dir: 'asc' })
  const query = p.tableQuery ?? local
  const setQuery = (q: TableQuery) => (p.onTableQuery ? p.onTableQuery(p.model.id, q) : setLocal(q))
  const { page, sort, dir } = query
  const t = p.result.table ?? null
  if (!t) return null
  const pages = Math.max(1, Math.ceil(t.total_rows / t.page_size))
  const toggle = (key: string) =>
    setQuery(
      sort === key
        ? { page: 1, sort, dir: dir === 'asc' ? 'desc' : 'asc' }
        : { page: 1, sort: key, dir: 'asc' },
    )
  return (
    <div className="flex h-full min-h-0 flex-col gap-2" data-testid="table-widget">
      <div className={cn('min-h-0 flex-1 overflow-auto', p.loading && 'opacity-60')}>
        <Table>
          <TableHeader>
            <TableRow>
              {t.columns.map((c) => (
                <TableHead
                  key={c.key}
                  className={c.numeric ? 'text-right' : undefined}
                  aria-sort={
                    t.sort === c.key ? (t.sort_dir === 'asc' ? 'ascending' : 'descending') : 'none'
                  }
                >
                  <button
                    type="button"
                    onClick={() => toggle(c.key)}
                    className="inline-flex items-center gap-1 font-medium hover:text-foreground"
                    aria-label={`Sort by ${c.label}`}
                  >
                    {c.label}
                    {t.sort === c.key &&
                      (t.sort_dir === 'asc' ? (
                        <ArrowUp className="size-3" />
                      ) : (
                        <ArrowDown className="size-3" />
                      ))}
                  </button>
                </TableHead>
              ))}
            </TableRow>
          </TableHeader>
          <TableBody>
            {t.rows.map((row, i) => (
              <TableRow key={i}>
                {row.map((cell, j) => (
                  <TableCell
                    key={j}
                    className={cn('tabular-nums', t.columns[j]?.numeric && 'text-right')}
                  >
                    {cell ?? <span className="text-muted-foreground">—</span>}
                  </TableCell>
                ))}
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </div>
      <div className="flex items-center justify-between gap-2 text-xs text-muted-foreground">
        <span>
          {t.total_rows} {t.total_rows === 1 ? 'row' : 'rows'}
          {t.truncated ? ' (limited)' : ''}
        </span>
        <div className="flex items-center gap-1">
          <Button
            variant="ghost"
            size="icon"
            aria-label="Previous page"
            disabled={page <= 1}
            onClick={() => setQuery({ ...query, page: page - 1 })}
          >
            <ChevronLeft className="size-4" />
          </Button>
          <span aria-live="polite">
            Page {t.page} of {pages}
          </span>
          <Button
            variant="ghost"
            size="icon"
            aria-label="Next page"
            disabled={page >= pages}
            onClick={() => setQuery({ ...query, page: page + 1 })}
          >
            <ChevronRight className="size-4" />
          </Button>
        </div>
      </div>
    </div>
  )
}

// ------------------------------------------------------------------ frame --------------------
export function WidgetContent(p: WidgetProps) {
  switch (p.model.visualization_type) {
    case 'kpi':
      return <KPIWidget result={p.result} />
    case 'bar':
    case 'horizontal_bar':
      return <BarChartWidget {...p} />
    case 'line':
      return <LineChartWidget {...p} />
    case 'area':
      return <AreaChartWidget {...p} />
    case 'pie':
      return <PieChartWidget {...p} />
    case 'donut':
      return <DonutChartWidget {...p} />
    case 'scatter':
      return <ScatterChartWidget {...p} />
    case 'table':
      return <DataTableWidget {...p} />
  }
}

export function WidgetSkeleton({ title }: { title: string }) {
  return (
    <div className="flex h-full flex-col gap-3" aria-busy="true" aria-label={`Loading ${title}`}>
      <Skeleton className="h-4 w-1/2" />
      <Skeleton className="min-h-0 flex-1" />
    </div>
  )
}

export function WidgetError({ result }: { result: WidgetResult }) {
  return (
    <div role="alert" className="flex h-full flex-col justify-center gap-1 text-sm">
      <p className="flex items-center gap-1.5 font-medium text-destructive">
        <AlertTriangle className="size-4" />
        {result.status === 'unavailable' ? 'Source unavailable' : 'Could not calculate'}
      </p>
      <p className="text-muted-foreground">
        {result.message ?? 'This widget could not be calculated.'}
      </p>
    </div>
  )
}
