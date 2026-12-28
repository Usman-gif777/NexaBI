import { useState } from 'react'
import { Loader2, Pencil, Play, Save, Trash2 } from 'lucide-react'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Select } from '@/components/ui/select'
import {
  useCalculateKpi,
  useDeleteKpi,
  useKpiPreview,
  useKpiTemplates,
  useSaveKpi,
} from '@/features/calculations/api'
import { ConfirmDelete } from '@/features/calculations/confirm-delete'
import { FieldSelect } from '@/features/calculations/field-select'
import { FilterBuilder } from '@/features/calculations/filter-builder'
import { toFilterGroup, type DraftCondition } from '@/features/calculations/filter-utils'
import type {
  AggSpec,
  AnyResult,
  FieldRef,
  FormatType,
  KPI,
  KPIConfig,
  KPITemplate,
} from '@/features/calculations/types'
import { AGG_LABELS, describeError, type FieldOption } from '@/features/calculations/utils'
import { toast } from '@/lib/toast-store'

type Kind = 'aggregation' | 'ratio' | 'comparison'
type Grain = 'year' | 'quarter' | 'month' | 'week' | 'day'
type Metric = 'current' | 'previous' | 'difference' | 'percentage_change' | 'growth_rate'
interface Slot {
  field?: FieldRef
  aggregation: string
}
const EMPTY: Slot = { aggregation: '' }

function SlotEditor({
  id,
  label,
  options,
  value,
  onChange,
}: {
  id: string
  label: string
  options: FieldOption[]
  value: Slot
  onChange: (s: Slot) => void
}) {
  const opt = options.find(
    (o) => value.field && o.ref.id === value.field.id && o.ref.kind === value.field.kind,
  )
  const aggs = opt ? opt.aggregations : []
  return (
    <div className="grid gap-3 sm:grid-cols-2">
      <FieldSelect
        id={`${id}-field`}
        label={`${label} field`}
        options={options}
        value={value.field}
        onChange={(f) => onChange({ field: f, aggregation: '' })}
      />
      <div className="space-y-1.5">
        <Label htmlFor={`${id}-agg`}>{label} aggregation</Label>
        <Select
          id={`${id}-agg`}
          value={value.aggregation}
          disabled={!opt}
          onChange={(e) => onChange({ ...value, aggregation: e.target.value })}
        >
          <option value="">Select…</option>
          {aggs.map((a) => (
            <option key={a} value={a}>
              {AGG_LABELS[a] ?? a}
            </option>
          ))}
        </Select>
      </div>
    </div>
  )
}

const spec = (s: Slot): AggSpec | null =>
  s.aggregation && s.field ? { field: s.field, aggregation: s.aggregation } : null

interface Props {
  worksheetId: string
  options: FieldOption[]
  kpis: KPI[]
  onResult: (s: { pending: boolean; error: string | null; result: AnyResult | null }) => void
}

export function KpiBuilder({ worksheetId, options, kpis, onResult }: Props) {
  const templates = useKpiTemplates()
  const preview = useKpiPreview(worksheetId)
  const save = useSaveKpi(worksheetId)
  const del = useDeleteKpi(worksheetId)
  const calc = useCalculateKpi()

  const [editing, setEditing] = useState<KPI | null>(null)
  const [name, setName] = useState('')
  const [kind, setKind] = useState<Kind>('aggregation')
  const [format, setFormat] = useState<FormatType>('number')
  const [value, setValue] = useState<Slot>(EMPTY)
  const [num, setNum] = useState<Slot>(EMPTY)
  const [den, setDen] = useState<Slot>(EMPTY)
  const [multiplier, setMultiplier] = useState('1')
  const [dateField, setDateField] = useState<FieldRef | undefined>()
  const [grain, setGrain] = useState<Grain>('month')
  const [comparison, setComparison] = useState<'previous_period' | 'year_over_year'>(
    'previous_period',
  )
  const [period, setPeriod] = useState('')
  const [metric, setMetric] = useState<Metric>('percentage_change')
  const [logic, setLogic] = useState<'and' | 'or'>('and')
  const [drafts, setDrafts] = useState<DraftCondition[]>([])
  const [error, setError] = useState<string | null>(null)
  const [toDelete, setToDelete] = useState<KPI | null>(null)

  const dateOptions = options.filter(
    (o) => o.usable && (o.type === 'date' || o.type === 'datetime'),
  )

  const config = (): KPIConfig | null => {
    const filters = toFilterGroup(logic, drafts)
    if (kind === 'aggregation') {
      const v = spec(value)
      return v ? { type: 'aggregation', value: v, filters } : null
    }
    if (kind === 'ratio') {
      const n = spec(num)
      const d = spec(den)
      const m = Number(multiplier)
      return n && d && Number.isFinite(m)
        ? { type: 'ratio', numerator: n, denominator: d, multiplier: m, filters }
        : null
    }
    const v = spec(value)
    return v && dateField
      ? {
          type: 'comparison',
          value: v,
          date_field: dateField,
          grain,
          comparison,
          period: period.trim() || null,
          metric,
          filters,
        }
      : null
  }
  const cfg = config()

  const applyTemplate = (t: KPITemplate) => {
    // Templates only pre-fill the shape and aggregations; the user still selects every field.
    setEditing(null)
    setName(t.name)
    setKind(t.calculation_type)
    setFormat(t.format_type)
    setMultiplier(String(t.multiplier ?? 1))
    const agg = (slot: string) => t.slots.find((s) => s.slot === slot)?.default_aggregation ?? ''
    setValue({ aggregation: agg('value') })
    setNum({ aggregation: agg('numerator') })
    setDen({ aggregation: agg('denominator') })
    setError(null)
  }

  const load = (k: KPI) => {
    setEditing(k)
    setName(k.name)
    setFormat(k.format_type)
    const c = k.configuration
    setKind(c.type)
    setDrafts((c.filters?.conditions ?? []).map((cond, i) => ({ key: i + 1, cond })))
    setLogic(c.filters?.logic ?? 'and')
    if (c.type === 'aggregation')
      setValue({ field: c.value.field, aggregation: c.value.aggregation })
    if (c.type === 'ratio') {
      setNum({ field: c.numerator.field, aggregation: c.numerator.aggregation })
      setDen({ field: c.denominator.field, aggregation: c.denominator.aggregation })
      setMultiplier(String(c.multiplier))
    }
    if (c.type === 'comparison') {
      setValue({ field: c.value.field, aggregation: c.value.aggregation })
      setDateField(c.date_field)
      setGrain(c.grain)
      setComparison(c.comparison)
      setPeriod(c.period ?? '')
      setMetric(c.metric)
    }
    setError(null)
  }

  const reset = () => {
    setEditing(null)
    setName('')
    setValue(EMPTY)
    setNum(EMPTY)
    setDen(EMPTY)
    setDrafts([])
    setPeriod('')
    setError(null)
  }

  const run = () => {
    if (!cfg) return
    onResult({ pending: true, error: null, result: null })
    preview.mutate(
      { format_type: format, configuration: cfg },
      {
        onSuccess: (data) =>
          onResult({
            pending: false,
            error: null,
            result: { kind: 'kpi', label: name.trim() || 'KPI preview', data },
          }),
        onError: (e) => onResult({ pending: false, error: describeError(e), result: null }),
      },
    )
  }

  return (
    <div className="space-y-6">
      <section aria-label="KPI templates" className="space-y-2">
        <h3 className="text-sm font-semibold">Start from a template</h3>
        <p className="text-xs text-muted-foreground">
          Templates only pre-fill the KPI shape. You always choose the fields yourself.
        </p>
        {templates.isPending && <p className="text-sm text-muted-foreground">Loading templates…</p>}
        {templates.isError && (
          <p role="alert" className="text-sm text-destructive">
            {templates.error.message}
          </p>
        )}
        <div className="flex flex-wrap gap-2">
          {templates.data?.map((t) => (
            <Button
              key={t.id}
              type="button"
              variant="outline"
              size="sm"
              title={t.description}
              onClick={() => applyTemplate(t)}
            >
              {t.name}
            </Button>
          ))}
        </div>
      </section>

      <form
        className="space-y-4"
        onSubmit={(e) => {
          e.preventDefault()
          if (!cfg) return
          setError(null)
          save.mutate(
            { id: editing?.id, body: { name, format_type: format, configuration: cfg } },
            {
              onSuccess: () => {
                toast.success(`Saved KPI “${name}”.`)
                reset()
              },
              onError: (err) => setError(describeError(err)),
            },
          )
        }}
      >
        <h3 className="text-sm font-semibold">{editing ? `Edit “${editing.name}”` : 'New KPI'}</h3>
        <div className="grid gap-3 sm:grid-cols-3">
          <div className="space-y-1.5">
            <Label htmlFor="kpi-name">KPI name</Label>
            <Input
              id="kpi-name"
              value={name}
              onChange={(e) => setName(e.target.value)}
              maxLength={120}
            />
          </div>
          <div className="space-y-1.5">
            <Label htmlFor="kpi-type">KPI type</Label>
            <Select id="kpi-type" value={kind} onChange={(e) => setKind(e.target.value as Kind)}>
              <option value="aggregation">Basic (aggregation)</option>
              <option value="ratio">Ratio</option>
              <option value="comparison">Comparison over time</option>
            </Select>
          </div>
          <div className="space-y-1.5">
            <Label htmlFor="kpi-format">Format</Label>
            <Select
              id="kpi-format"
              value={format}
              onChange={(e) => setFormat(e.target.value as FormatType)}
            >
              <option value="number">Number</option>
              <option value="currency">Currency</option>
              <option value="percentage">Percentage</option>
            </Select>
          </div>
        </div>

        {kind === 'aggregation' && (
          <SlotEditor
            id="kpi-value"
            label="Value"
            options={options}
            value={value}
            onChange={setValue}
          />
        )}
        {kind === 'ratio' && (
          <>
            <SlotEditor
              id="kpi-num"
              label="Numerator"
              options={options}
              value={num}
              onChange={setNum}
            />
            <SlotEditor
              id="kpi-den"
              label="Denominator"
              options={options}
              value={den}
              onChange={setDen}
            />
            <div className="max-w-xs space-y-1.5">
              <Label htmlFor="kpi-mult">Multiplier (100 for a percentage)</Label>
              <Input
                id="kpi-mult"
                type="number"
                value={multiplier}
                onChange={(e) => setMultiplier(e.target.value)}
              />
            </div>
          </>
        )}
        {kind === 'comparison' && (
          <>
            <SlotEditor
              id="kpi-value"
              label="Value"
              options={options}
              value={value}
              onChange={setValue}
            />
            <div className="grid gap-3 sm:grid-cols-2">
              <FieldSelect
                id="kpi-date"
                label="Date field"
                options={dateOptions}
                value={dateField}
                onChange={setDateField}
              />
              <div className="space-y-1.5">
                <Label htmlFor="kpi-grain">Period type</Label>
                <Select
                  id="kpi-grain"
                  value={grain}
                  onChange={(e) => setGrain(e.target.value as Grain)}
                >
                  {(['year', 'quarter', 'month', 'week', 'day'] as const).map((g) => (
                    <option key={g} value={g}>
                      {g}
                    </option>
                  ))}
                </Select>
              </div>
              <div className="space-y-1.5">
                <Label htmlFor="kpi-cmp">Compare with</Label>
                <Select
                  id="kpi-cmp"
                  value={comparison}
                  onChange={(e) => setComparison(e.target.value as typeof comparison)}
                >
                  <option value="previous_period">Previous period</option>
                  <option value="year_over_year">Same period last year</option>
                </Select>
              </div>
              <div className="space-y-1.5">
                <Label htmlFor="kpi-period">Period (blank = latest in data)</Label>
                <Input
                  id="kpi-period"
                  value={period}
                  placeholder="2024, 2024-Q3, 2024-09…"
                  onChange={(e) => setPeriod(e.target.value)}
                />
              </div>
              <div className="space-y-1.5">
                <Label htmlFor="kpi-metric">Result</Label>
                <Select
                  id="kpi-metric"
                  value={metric}
                  onChange={(e) => setMetric(e.target.value as Metric)}
                >
                  <option value="percentage_change">Percentage change</option>
                  <option value="difference">Difference</option>
                  <option value="growth_rate">Growth rate (fraction)</option>
                  <option value="current">Current period value</option>
                  <option value="previous">Previous period value</option>
                </Select>
              </div>
            </div>
          </>
        )}

        <FilterBuilder
          options={options}
          logic={logic}
          onLogic={setLogic}
          drafts={drafts}
          onChange={setDrafts}
        />

        <div className="flex flex-wrap gap-2">
          <Button
            type="button"
            variant="outline"
            disabled={!cfg || preview.isPending}
            onClick={run}
          >
            {preview.isPending ? <Loader2 className="animate-spin" /> : <Play />} Preview KPI
          </Button>
          <Button type="submit" disabled={!cfg || !name.trim() || save.isPending}>
            {save.isPending ? <Loader2 className="animate-spin" /> : <Save />}{' '}
            {editing ? 'Save changes' : 'Save KPI'}
          </Button>
          {editing && (
            <Button type="button" variant="ghost" onClick={reset}>
              Cancel
            </Button>
          )}
        </div>
        {error && (
          <p
            role="alert"
            className="rounded-md border border-destructive/30 bg-destructive/5 px-3 py-2 text-sm"
          >
            {error}
          </p>
        )}
      </form>

      <section aria-label="Saved KPIs" className="space-y-2">
        <h3 className="text-sm font-semibold">Saved KPIs ({kpis.length})</h3>
        {kpis.length === 0 && <p className="text-sm text-muted-foreground">No KPIs yet.</p>}
        <ul className="space-y-2">
          {kpis.map((k) => (
            <li
              key={k.id}
              className="flex flex-wrap items-center justify-between gap-2 rounded-md border p-3"
            >
              <div className="min-w-0">
                <p className="font-medium">
                  {k.name} <Badge variant="outline">{k.calculation_type}</Badge>{' '}
                  {k.issues.length > 0 && <Badge variant="warning">Needs attention</Badge>}
                </p>
                {k.issues.map((i) => (
                  <p key={i} className="text-xs text-destructive">
                    {i}
                  </p>
                ))}
              </div>
              <div className="flex gap-1">
                <Button
                  variant="outline"
                  size="sm"
                  disabled={k.issues.length > 0 || calc.isPending}
                  onClick={() => {
                    onResult({ pending: true, error: null, result: null })
                    calc.mutate(k.id, {
                      onSuccess: (data) =>
                        onResult({
                          pending: false,
                          error: null,
                          result: { kind: 'kpi', label: k.name, data },
                        }),
                      onError: (e) =>
                        onResult({ pending: false, error: describeError(e), result: null }),
                    })
                  }}
                >
                  <Play /> Calculate<span className="sr-only"> {k.name}</span>
                </Button>
                <Button
                  variant="ghost"
                  size="icon"
                  aria-label={`Edit ${k.name}`}
                  onClick={() => load(k)}
                >
                  <Pencil />
                </Button>
                <Button
                  variant="ghost"
                  size="icon"
                  aria-label={`Delete ${k.name}`}
                  onClick={() => {
                    del.reset()
                    setToDelete(k)
                  }}
                >
                  <Trash2 />
                </Button>
              </div>
            </li>
          ))}
        </ul>
      </section>
      <ConfirmDelete
        title="Delete KPI?"
        description={`“${toDelete?.name ?? ''}” will be permanently deleted.`}
        open={toDelete !== null}
        pending={del.isPending}
        error={del.isError ? describeError(del.error) : null}
        onOpenChange={(o) => !o && setToDelete(null)}
        onConfirm={() =>
          toDelete &&
          del.mutate(toDelete.id, {
            onSuccess: () => {
              toast.success(`Deleted “${toDelete.name}”.`)
              setToDelete(null)
            },
          })
        }
      />
    </div>
  )
}
