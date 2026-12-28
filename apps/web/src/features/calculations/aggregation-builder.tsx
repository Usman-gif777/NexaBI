import { useMemo, useState } from 'react'
import { Loader2, Play } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { Label } from '@/components/ui/label'
import { Select } from '@/components/ui/select'
import { useAggregate } from '@/features/calculations/api'
import { FieldSelect } from '@/features/calculations/field-select'
import { FilterBuilder } from '@/features/calculations/filter-builder'
import { toFilterGroup, type DraftCondition } from '@/features/calculations/filter-utils'
import type { AnyResult, FieldRef, Grain } from '@/features/calculations/types'
import { AGG_LABELS, describeError, refKey, type FieldOption } from '@/features/calculations/utils'

interface Props {
  worksheetId: string
  options: FieldOption[]
  onResult: (s: { pending: boolean; error: string | null; result: AnyResult | null }) => void
}

const GRAINS: Grain[] = ['year', 'quarter', 'month', 'week', 'day', 'month_name', 'year_month']

export function AggregationBuilder({ worksheetId, options, onResult }: Props) {
  const aggregate = useAggregate(worksheetId)
  const [field, setField] = useState<FieldRef | undefined>()
  const [agg, setAgg] = useState('')
  const [groupBy, setGroupBy] = useState<FieldRef | undefined>()
  const [grain, setGrain] = useState<Grain>('month')
  const [logic, setLogic] = useState<'and' | 'or'>('and')
  const [drafts, setDrafts] = useState<DraftCondition[]>([])

  const selected = options.find((o) => field && refKey(o.ref) === refKey(field))
  const groupOpt = options.find((o) => groupBy && refKey(o.ref) === refKey(groupBy))
  const isDate = groupOpt?.type === 'date' || groupOpt?.type === 'datetime'
  const aggs = useMemo(() => {
    if (!selected) return ['count']
    return selected.aggregations
  }, [selected])
  const groupable = options.filter((o) => o.usable && !o.isMeasure)
  const ready = agg !== '' && (agg === 'count' || field !== undefined)

  const run = () => {
    const label = `${AGG_LABELS[agg] ?? agg}${selected ? ` of ${selected.name}` : ''}${groupOpt ? ` by ${groupOpt.name}` : ''}`
    onResult({ pending: true, error: null, result: null })
    aggregate.mutate(
      {
        aggregation: agg,
        ...(agg !== 'count' && field ? { field } : {}),
        filters: toFilterGroup(logic, drafts),
        ...(groupBy
          ? { group_by: { field: groupBy, ...(isDate ? { date_grain: grain } : {}) } }
          : {}),
      },
      {
        onSuccess: (data) =>
          onResult({ pending: false, error: null, result: { kind: 'aggregation', label, data } }),
        onError: (e) => onResult({ pending: false, error: describeError(e), result: null }),
      },
    )
  }

  return (
    <form
      className="space-y-5"
      onSubmit={(e) => {
        e.preventDefault()
        if (ready) run()
      }}
    >
      <div className="grid gap-3 sm:grid-cols-2">
        <FieldSelect
          id="agg-field"
          label="Field to aggregate"
          options={options}
          value={field}
          onChange={(f) => {
            setField(f)
            setAgg('')
          }}
        />
        <div className="space-y-1.5">
          <Label htmlFor="agg-op">Aggregation</Label>
          <Select id="agg-op" value={agg} onChange={(e) => setAgg(e.target.value)}>
            <option value="">Select an aggregation…</option>
            {aggs.map((a) => (
              <option key={a} value={a}>
                {AGG_LABELS[a] ?? a}
              </option>
            ))}
            {!aggs.includes('count') && <option value="count">{AGG_LABELS.count}</option>}
          </Select>
        </div>
        <FieldSelect
          id="agg-group"
          label="Group by (optional)"
          options={groupable}
          value={groupBy}
          placeholder="No grouping"
          onChange={setGroupBy}
        />
        {isDate && (
          <div className="space-y-1.5">
            <Label htmlFor="agg-grain">Date grouping</Label>
            <Select
              id="agg-grain"
              value={grain}
              onChange={(e) => setGrain(e.target.value as Grain)}
            >
              {GRAINS.map((g) => (
                <option key={g} value={g}>
                  {g.replace('_', ' ')}
                </option>
              ))}
            </Select>
          </div>
        )}
      </div>
      <FilterBuilder
        options={options}
        logic={logic}
        onLogic={setLogic}
        drafts={drafts}
        onChange={setDrafts}
      />
      <Button type="submit" disabled={!ready || aggregate.isPending}>
        {aggregate.isPending ? <Loader2 className="animate-spin" /> : <Play />} Run aggregation
      </Button>
    </form>
  )
}
