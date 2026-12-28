import { useEffect, useMemo, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { AlertTriangle, ArrowLeft, ArrowRight, Check, Loader2, Trash2 } from 'lucide-react'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card, CardContent } from '@/components/ui/card'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Select } from '@/components/ui/select'
import { Skeleton } from '@/components/ui/skeleton'
import { Textarea } from '@/components/ui/textarea'
import { useFieldCatalog, useKpis } from '@/features/calculations/api'
import type { CatalogField, FieldRef } from '@/features/calculations/types'
import { AGG_LABELS, describeError } from '@/features/calculations/utils'
import { useDataSources } from '@/features/data-sources/api'
import { useGenerate, usePlan } from '@/features/dashboards/api'
import {
  VIZ_LABELS,
  type ChartPlanItem,
  type DashboardPlan,
  type GenerateRequest,
  type LayoutPreset,
  type MeasureSpec,
  type Purpose,
  type Visualization,
  type WidgetBody,
} from '@/features/dashboards/types'
import { VisualizationPreview } from '@/features/dashboards/visualization-preview'
import { VisualizationSelector } from '@/features/dashboards/visualization-selector'
import { useProjects } from '@/features/projects/api'
import { useWorksheets } from '@/features/worksheets/api'

const STEPS = [
  'Basic information',
  'KPIs',
  'Dimensions',
  'Measures',
  'Visualizations',
  'Generate',
] as const

interface MeasurePick {
  fieldId: string | 'records'
  aggregation: string
}

interface Chart {
  key: string
  purpose: Purpose
  item: ChartPlanItem
  reason: string | null
}

const purposeFor = (c: ChartPlanItem): Purpose =>
  c.visualization === 'scatter'
    ? 'compare_measures'
    : c.visualization === 'line' || c.visualization === 'area'
      ? 'change_over_time'
      : c.visualization === 'pie' || c.visualization === 'donut'
        ? 'proportions'
        : 'compare_categories'

function toChart(w: WidgetBody, reason: string | null, i: number): Chart | null {
  const s = w.source_definition
  if (s.type !== 'aggregation' || w.visualization_type === 'kpi') return null
  const item: ChartPlanItem = {
    visualization: w.visualization_type,
    title: w.title,
    dimension: s.dimension ?? null,
    measures: s.measures,
    date_grain: s.date_grain ?? null,
    reason,
  }
  return {
    key: `c${i}-${Math.random().toString(36).slice(2, 7)}`,
    purpose: purposeFor(item),
    reason,
    item,
  }
}

const DEFAULT_LIMITS: Partial<Record<Visualization, number>> = {
  bar: 12,
  horizontal_bar: 20,
  pie: 12,
  donut: 12,
  scatter: 50,
}

/** Mirrors the server's generation defaults so the preview shows exactly what will be saved. */
function ordering(c: ChartPlanItem) {
  const isDate = Boolean(c.date_grain)
  const series = c.visualization === 'line' || c.visualization === 'area'
  const byKey = series || isDate
  return {
    sort_by: (byKey ? 'key' : 'value') as 'key' | 'value',
    sort_dir: (byKey ? 'asc' : 'desc') as 'asc' | 'desc',
    limit: isDate ? 366 : (DEFAULT_LIMITS[c.visualization] ?? 20),
  }
}

function chartBody(c: ChartPlanItem, worksheetId: string): WidgetBody {
  return {
    title: c.title ?? 'Chart',
    visualization_type: c.visualization,
    source_worksheet_id: worksheetId,
    source_definition: {
      type: 'aggregation',
      measures: c.measures,
      dimension: c.dimension ?? null,
      date_grain: c.date_grain ?? null,
      ...ordering(c),
    },
  }
}

export function DashboardCreationWizard({ initialProjectId }: { initialProjectId?: string }) {
  const navigate = useNavigate()
  const [step, setStep] = useState(0)
  const [name, setName] = useState('')
  const [description, setDescription] = useState('')
  const [projectId, setProjectId] = useState(initialProjectId ?? '')
  const [dataSourceId, setDataSourceId] = useState('')
  const [worksheetId, setWorksheetId] = useState('')
  const [kpiIds, setKpiIds] = useState<string[]>([])
  const [dimIds, setDimIds] = useState<string[]>([])
  const [picks, setPicks] = useState<MeasurePick[]>([])
  const [preset, setPreset] = useState<LayoutPreset>('standard')
  const [charts, setCharts] = useState<Chart[] | null>(null)
  const [plan, setPlan] = useState<DashboardPlan | null>(null)
  const [planError, setPlanError] = useState<string | null>(null)
  const [genError, setGenError] = useState<string | null>(null)

  const projects = useProjects()
  const sources = useDataSources(projectId || undefined)
  const sheets = useWorksheets(dataSourceId || undefined, Boolean(dataSourceId))
  const catalog = useFieldCatalog(worksheetId)
  const kpis = useKpis(worksheetId)
  const planMut = usePlan()
  const generate = useGenerate()

  const readySources = (sources.data ?? []).filter(
    (d) => d.status === 'processed' || d.status === 'partially_processed',
  )
  const readySheets = (sheets.data ?? []).filter((w) => w.status === 'processed')
  const fields = catalog.data?.fields ?? []
  const dimFields = fields.filter((f) => f.usable && f.role === 'dimension')
  const measureFields = fields.filter((f) => f.usable && f.role === 'measure')
  const worksheetKpis = kpis.data?.items ?? []

  const measures: MeasureSpec[] = useMemo(
    () =>
      picks.map((p) =>
        p.fieldId === 'records'
          ? { aggregation: 'count', label: 'Count of records' }
          : { field: { kind: 'column', id: p.fieldId } as FieldRef, aggregation: p.aggregation },
      ),
    [picks],
  )
  const dimensions: FieldRef[] = dimIds.map((id) => ({ kind: 'column', id }))

  const request = (extra: Partial<GenerateRequest> = {}): GenerateRequest => ({
    project_id: projectId,
    name: name.trim(),
    description,
    worksheet_id: worksheetId,
    kpi_ids: kpiIds,
    dimensions,
    measures,
    layout_preset: preset,
    ...extra,
  })

  // Re-plan only when the selections that drive the plan change.
  const planKey = JSON.stringify([worksheetId, kpiIds, dimIds, picks, preset])
  const plannedFor = useRef('')
  useEffect(() => {
    if (step < 4 || plannedFor.current === planKey) return
    plannedFor.current = planKey
    setPlanError(null)
    planMut.mutate(request(), {
      onSuccess: (p) => {
        setPlan(p)
        setCharts(
          p.pages
            .flatMap((pg) => pg.widgets)
            .flatMap((w, i) => {
              const c = toChart(w.body, w.reason, i)
              return c ? [c] : []
            }),
        )
      },
      onError: (e) => {
        plannedFor.current = ''
        setPlanError(describeError(e))
      },
    })
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [step, planKey])

  const toggle = <T,>(list: T[], v: T): T[] =>
    list.includes(v) ? list.filter((x) => x !== v) : [...list, v]

  const canNext =
    step === 0
      ? name.trim().length > 0 && Boolean(projectId && dataSourceId && worksheetId)
      : step === 1
        ? true
        : step === 2
          ? true
          : step === 3
            ? true
            : step === 4
              ? charts !== null && !planMut.isPending
              : false
  const nothingSelected = kpiIds.length === 0 && (charts?.length ?? 0) === 0

  const submit = async () => {
    setGenError(null)
    try {
      const d = await generate.mutateAsync(
        request({ charts: (charts ?? []).map((c) => ({ ...c.item, ...ordering(c.item) })) }),
      )
      navigate(`/dashboards/${d.id}`)
    } catch (e) {
      setGenError(describeError(e))
    }
  }

  return (
    <div className="space-y-5">
      <ol className="flex flex-wrap gap-2" aria-label="Wizard steps">
        {STEPS.map((s, i) => (
          <li
            key={s}
            aria-current={i === step ? 'step' : undefined}
            className={`flex items-center gap-1.5 rounded-full border px-3 py-1 text-xs ${
              i === step ? 'border-primary bg-primary/10 font-medium' : 'text-muted-foreground'
            }`}
          >
            {i < step ? <Check className="size-3" /> : <span>{i + 1}</span>}
            {s}
          </li>
        ))}
      </ol>

      <Card>
        <CardContent className="space-y-4 pt-6">
          {step === 0 && (
            <div className="grid max-w-xl gap-4">
              <div className="space-y-1.5">
                <Label htmlFor="w-name">Dashboard name</Label>
                <Input
                  id="w-name"
                  value={name}
                  maxLength={120}
                  onChange={(e) => setName(e.target.value)}
                />
              </div>
              <div className="space-y-1.5">
                <Label htmlFor="w-desc">Description (optional)</Label>
                <Textarea
                  id="w-desc"
                  value={description}
                  onChange={(e) => setDescription(e.target.value)}
                />
              </div>
              <div className="space-y-1.5">
                <Label htmlFor="w-project">Project</Label>
                <Select
                  id="w-project"
                  value={projectId}
                  onChange={(e) => {
                    setProjectId(e.target.value)
                    setDataSourceId('')
                    setWorksheetId('')
                  }}
                >
                  <option value="">Select a project…</option>
                  {(projects.data ?? []).map((p) => (
                    <option key={p.id} value={p.id}>
                      {p.name}
                    </option>
                  ))}
                </Select>
              </div>
              <div className="space-y-1.5">
                <Label htmlFor="w-source">Data source</Label>
                <Select
                  id="w-source"
                  value={dataSourceId}
                  disabled={!projectId}
                  onChange={(e) => {
                    setDataSourceId(e.target.value)
                    setWorksheetId('')
                  }}
                >
                  <option value="">Select a data source…</option>
                  {readySources.map((d) => (
                    <option key={d.id} value={d.id}>
                      {d.original_filename}
                    </option>
                  ))}
                </Select>
                {projectId && !sources.isPending && readySources.length === 0 && (
                  <p className="text-xs text-muted-foreground">
                    This project has no processed data source. Upload and process one first.
                  </p>
                )}
              </div>
              <div className="space-y-1.5">
                <Label htmlFor="w-sheet">Worksheet</Label>
                <Select
                  id="w-sheet"
                  value={worksheetId}
                  disabled={!dataSourceId}
                  onChange={(e) => {
                    setWorksheetId(e.target.value)
                    setKpiIds([])
                    setDimIds([])
                    setPicks([])
                    setCharts(null)
                  }}
                >
                  <option value="">Select a worksheet…</option>
                  {readySheets.map((w) => (
                    <option key={w.id} value={w.id}>
                      {w.name} ({w.total_rows} rows)
                    </option>
                  ))}
                </Select>
              </div>
              <div className="space-y-1.5">
                <Label htmlFor="w-preset">Layout</Label>
                <Select
                  id="w-preset"
                  value={preset}
                  onChange={(e) => setPreset(e.target.value as LayoutPreset)}
                >
                  <option value="standard">Standard</option>
                  <option value="compact">Compact (narrower charts)</option>
                </Select>
              </div>
            </div>
          )}

          {step >= 1 && step <= 3 && catalog.isPending && <Skeleton className="h-32" />}
          {step >= 1 && catalog.isError && (
            <p role="alert" className="text-sm text-destructive">
              {describeError(catalog.error)}
            </p>
          )}
          {step >= 1 && step <= 3 && catalog.data && catalog.data.warnings.length > 0 && (
            <div
              role="note"
              className="rounded-lg border border-warning/40 bg-warning/10 p-3 text-sm"
            >
              <p className="flex items-center gap-1.5 font-medium">
                <AlertTriangle className="size-4 text-warning" /> Source warnings
              </p>
              <ul className="list-disc pl-6 text-muted-foreground">
                {catalog.data.warnings.map((w) => (
                  <li key={w}>{w}</li>
                ))}
              </ul>
            </div>
          )}

          {step === 1 && catalog.data && (
            <Picker
              title="Select saved KPIs"
              empty="No saved KPIs on this worksheet. You can create them in the calculation workspace, or continue with charts only."
            >
              {worksheetKpis.map((k) => (
                <PickRow
                  key={k.id}
                  id={`kpi-${k.id}`}
                  checked={kpiIds.includes(k.id)}
                  disabled={k.issues.length > 0}
                  onChange={() => setKpiIds(toggle(kpiIds, k.id))}
                  label={k.name}
                  meta={`${catalog.data.worksheet_name} · ${k.calculation_type} · ${k.format_type}`}
                  warning={k.issues[0]}
                />
              ))}
            </Picker>
          )}

          {step === 2 && (
            <Picker
              title="Select dimensions (fields to group by)"
              empty="No dimension fields were detected on this worksheet."
            >
              {dimFields.map((f) => (
                <PickRow
                  key={f.id}
                  id={`dim-${f.id}`}
                  checked={dimIds.includes(f.id)}
                  onChange={() => setDimIds(toggle(dimIds, f.id))}
                  label={f.name}
                  meta={`${f.data_type} · ${f.distinct_count} distinct`}
                />
              ))}
            </Picker>
          )}

          {step === 3 && <MeasureStep fields={measureFields} picks={picks} setPicks={setPicks} />}

          {step === 4 && (
            <div className="space-y-4">
              <h2 className="text-base font-semibold">Recommended visualizations</h2>
              <p className="text-sm text-muted-foreground">
                Recommendations follow fixed rules about field types and category counts. Previews
                are real calculations of your data. Change any chart to another valid type, or
                remove it.
              </p>
              {planMut.isPending && <Skeleton className="h-40" aria-label="Planning charts" />}
              {planError && (
                <p role="alert" className="text-sm text-destructive">
                  {planError}
                </p>
              )}
              {plan?.warnings.map((w) => (
                <p key={w} role="note" className="text-sm text-muted-foreground">
                  ⚠ {w}
                </p>
              ))}
              {charts && charts.length === 0 && !planMut.isPending && (
                <p className="text-sm text-muted-foreground">
                  No charts are planned. Go back to select dimensions and measures, or continue with
                  KPIs only.
                </p>
              )}
              <div className="grid gap-4 lg:grid-cols-2">
                {charts?.map((c) => (
                  <ChartCard
                    key={c.key}
                    chart={c}
                    projectId={projectId}
                    worksheetId={worksheetId}
                    onChange={(item) =>
                      setCharts(
                        (cur) => cur?.map((x) => (x.key === c.key ? { ...x, item } : x)) ?? cur,
                      )
                    }
                    onRemove={() => setCharts((cur) => cur?.filter((x) => x.key !== c.key) ?? cur)}
                  />
                ))}
              </div>
            </div>
          )}

          {step === 5 && (
            <div className="space-y-3 text-sm">
              <h2 className="text-base font-semibold">Review</h2>
              <dl className="grid grid-cols-[8rem_1fr] gap-y-1">
                <dt className="text-muted-foreground">Name</dt>
                <dd>{name}</dd>
                <dt className="text-muted-foreground">Worksheet</dt>
                <dd>{catalog.data?.worksheet_name}</dd>
                <dt className="text-muted-foreground">KPIs</dt>
                <dd>{kpiIds.length}</dd>
                <dt className="text-muted-foreground">Charts</dt>
                <dd>{charts?.length ?? 0}</dd>
              </dl>
              <ul className="list-disc pl-6 text-muted-foreground">
                {charts?.map((c) => (
                  <li key={c.key}>
                    {c.item.title} — {VIZ_LABELS[c.item.visualization]}
                  </li>
                ))}
              </ul>
              {nothingSelected && (
                <p role="alert" className="text-destructive">
                  Select at least one KPI or keep at least one chart.
                </p>
              )}
              {genError && (
                <p role="alert" className="text-destructive">
                  {genError}
                </p>
              )}
              <p className="text-muted-foreground">
                Generating saves the dashboard definition. Values are calculated from your data each
                time the dashboard is opened.
              </p>
            </div>
          )}
        </CardContent>
      </Card>

      <div className="flex justify-between">
        <Button variant="outline" disabled={step === 0} onClick={() => setStep(step - 1)}>
          <ArrowLeft className="size-4" /> Back
        </Button>
        {step < 5 ? (
          <Button disabled={!canNext} onClick={() => setStep(step + 1)}>
            Next <ArrowRight className="size-4" />
          </Button>
        ) : (
          <Button disabled={nothingSelected || generate.isPending} onClick={() => void submit()}>
            {generate.isPending && <Loader2 className="size-4 animate-spin" />}
            {generate.isPending ? 'Generating…' : 'Generate dashboard'}
          </Button>
        )}
      </div>
    </div>
  )
}

function Picker({
  title,
  empty,
  children,
}: {
  title: string
  empty: string
  children: React.ReactNode
}) {
  const items = Array.isArray(children) ? children : [children]
  return (
    <div className="space-y-2">
      <h2 className="text-base font-semibold">{title}</h2>
      {items.length === 0 ? (
        <p className="text-sm text-muted-foreground">{empty}</p>
      ) : (
        <ul className="grid gap-2 sm:grid-cols-2">{children}</ul>
      )}
    </div>
  )
}

function PickRow({
  id,
  checked,
  disabled,
  onChange,
  label,
  meta,
  warning,
}: {
  id: string
  checked: boolean
  disabled?: boolean
  onChange: () => void
  label: string
  meta: string
  warning?: string
}) {
  return (
    <li className="rounded-lg border p-3">
      <label
        htmlFor={id}
        className={`flex items-start gap-2 ${disabled ? 'opacity-60' : 'cursor-pointer'}`}
      >
        <input
          id={id}
          type="checkbox"
          aria-label={label}
          className="mt-1"
          checked={checked}
          disabled={disabled}
          onChange={onChange}
        />
        <span className="min-w-0">
          <span className="block text-sm font-medium">{label}</span>
          <span className="block text-xs text-muted-foreground">{meta}</span>
          {warning && (
            <span className="mt-1 flex items-center gap-1 text-xs text-destructive">
              <AlertTriangle className="size-3" /> {warning}
            </span>
          )}
        </span>
      </label>
    </li>
  )
}

function MeasureStep({
  fields,
  picks,
  setPicks,
}: {
  fields: CatalogField[]
  picks: MeasurePick[]
  setPicks: (p: MeasurePick[]) => void
}) {
  const find = (id: string) => picks.find((p) => p.fieldId === id)
  const toggleField = (id: string, def: string) =>
    setPicks(
      find(id)
        ? picks.filter((p) => p.fieldId !== id)
        : [...picks, { fieldId: id, aggregation: def }],
    )
  return (
    <div className="space-y-2">
      <h2 className="text-base font-semibold">Select measures (numbers to aggregate)</h2>
      <ul className="grid gap-2 sm:grid-cols-2">
        <li className="rounded-lg border p-3">
          <label
            htmlFor="meas-records"
            className="flex cursor-pointer items-center gap-2 text-sm font-medium"
          >
            <input
              id="meas-records"
              aria-label="Count of records"
              type="checkbox"
              checked={Boolean(find('records'))}
              onChange={() => toggleField('records', 'count')}
            />
            Count of records
          </label>
        </li>
        {fields.map((f) => {
          const p = find(f.id)
          const aggs = f.aggregations.length ? f.aggregations : ['sum']
          return (
            <li key={f.id} className="rounded-lg border p-3">
              <label
                htmlFor={`meas-${f.id}`}
                className="flex cursor-pointer items-center gap-2 text-sm font-medium"
              >
                <input
                  id={`meas-${f.id}`}
                  aria-label={f.name}
                  type="checkbox"
                  checked={Boolean(p)}
                  onChange={() => toggleField(f.id, aggs.includes('sum') ? 'sum' : aggs[0]!)}
                />
                {f.name} <Badge variant="outline">{f.data_type}</Badge>
              </label>
              {p && (
                <div className="mt-2">
                  <Label htmlFor={`agg-${f.id}`} className="sr-only">
                    Aggregation for {f.name}
                  </Label>
                  <Select
                    id={`agg-${f.id}`}
                    value={p.aggregation}
                    onChange={(e) =>
                      setPicks(
                        picks.map((x) =>
                          x.fieldId === f.id ? { ...x, aggregation: e.target.value } : x,
                        ),
                      )
                    }
                  >
                    {aggs.map((a) => (
                      <option key={a} value={a}>
                        {AGG_LABELS[a] ?? a}
                      </option>
                    ))}
                  </Select>
                </div>
              )}
            </li>
          )
        })}
      </ul>
      {fields.length === 0 && (
        <p className="text-sm text-muted-foreground">
          No numeric measure fields were detected on this worksheet.
        </p>
      )}
    </div>
  )
}

function ChartCard({
  chart,
  projectId,
  worksheetId,
  onChange,
  onRemove,
}: {
  chart: Chart
  projectId: string
  worksheetId: string
  onChange: (c: ChartPlanItem) => void
  onRemove: () => void
}) {
  const c = chart.item
  const body = useMemo(() => chartBody(c, worksheetId), [c, worksheetId])
  return (
    <div className="space-y-2 rounded-xl border p-3" data-testid="chart-card">
      <div className="flex items-center justify-between gap-2">
        <h3 className="truncate text-sm font-medium">{c.title}</h3>
        <Button variant="ghost" size="icon" aria-label={`Remove ${c.title}`} onClick={onRemove}>
          <Trash2 className="size-4" />
        </Button>
      </div>
      <VisualizationSelector
        idPrefix={chart.key}
        worksheetId={worksheetId}
        purpose={chart.purpose}
        dimension={c.dimension}
        measures={c.measures}
        value={c.visualization as Visualization}
        onChange={(v) => onChange({ ...c, visualization: v })}
      />
      <VisualizationPreview projectId={projectId} body={body} />
    </div>
  )
}
