import { useState } from 'react'
import { ChevronDown, X } from 'lucide-react'
import { Input } from '@/components/ui/input'
import { useFilterOptions } from '@/features/dashboards/api'
import {
  filterIsActive,
  effectiveValue,
  type Interaction,
} from '@/features/dashboards/builder/interaction'
import { rangeProblem, summarize } from '@/features/dashboards/builder/filter-utils'
import type { FilterDefinition, FilterValue } from '@/features/dashboards/types'
import { useDebounced } from '@/lib/use-debounced'

/** One dashboard filter control. Options and ranges come from the server (bounded, never the whole column). */
export function FilterControl({
  def,
  interaction,
  onChange,
  onClear,
  suffix,
}: {
  def: FilterDefinition
  interaction: Interaction
  onChange: (id: string, v: FilterValue) => void
  onClear: (id: string) => void
  suffix?: string
}) {
  const value = effectiveValue(def, interaction)
  const active = filterIsActive(def, interaction)
  const t = def.filter_type
  return (
    <div className="flex flex-col gap-1" data-testid="filter-control" data-filter={def.title}>
      <div className="flex items-center justify-between gap-2">
        <span className="text-xs font-medium text-muted-foreground" id={`flt-${def.id}`}>
          {def.title}
          {suffix ? ` (${suffix})` : ''}
        </span>
        {active && (
          <button
            type="button"
            className="text-muted-foreground hover:text-foreground"
            aria-label={`Clear ${def.title} filter`}
            onClick={() => onClear(def.id)}
          >
            <X className="size-3.5" />
          </button>
        )}
      </div>
      {t === 'select' || t === 'multi_select' ? (
        <CategoryPicker
          def={def}
          value={value}
          multi={t === 'multi_select'}
          onChange={(v) => onChange(def.id, v)}
        />
      ) : t === 'text' ? (
        <TextFilter def={def} value={value} onChange={(v) => onChange(def.id, v)} />
      ) : (
        <RangeFilter def={def} value={value} onChange={(v) => onChange(def.id, v)} />
      )}
    </div>
  )
}

function CategoryPicker({
  def,
  value,
  multi,
  onChange,
}: {
  def: FilterDefinition
  value: FilterValue
  multi: boolean
  onChange: (v: FilterValue) => void
}) {
  const [open, setOpen] = useState(false)
  const [q, setQ] = useState('')
  const dq = useDebounced(q, 300)
  const opts = useFilterOptions({
    worksheetId: def.worksheet_id ?? '',
    columnId: def.column_id,
    q: dq,
    mode: 'categories',
    enabled: open,
  })
  const selected = value.values ?? []
  const toggle = (v: string | null) => {
    if (!multi) return onChange({ values: selected.includes(v) ? [] : [v] })
    onChange({ values: selected.includes(v) ? selected.filter((x) => x !== v) : [...selected, v] })
  }
  return (
    <div className="relative">
      <button
        type="button"
        aria-haspopup="listbox"
        aria-expanded={open}
        aria-labelledby={`flt-${def.id}`}
        onClick={() => setOpen(!open)}
        className="flex h-9 w-full min-w-40 items-center justify-between gap-2 rounded-md border border-input bg-card px-3 text-sm shadow-card"
      >
        <span className="truncate">{summarize(def.filter_type, value)}</span>
        <ChevronDown className="size-4 shrink-0 text-muted-foreground" />
      </button>
      {open && (
        <div className="absolute z-30 mt-1 w-64 rounded-lg border bg-popover p-2 text-popover-foreground shadow-pop">
          <Input
            aria-label={`Search ${def.title} values`}
            placeholder="Search…"
            value={q}
            onChange={(e) => setQ(e.target.value)}
          />
          <ul
            className="mt-2 max-h-56 space-y-0.5 overflow-auto"
            role="listbox"
            aria-multiselectable={multi}
          >
            {opts.isPending && (
              <li className="px-2 py-1 text-xs text-muted-foreground">Loading values…</li>
            )}
            {opts.isError && (
              <li role="alert" className="px-2 py-1 text-xs text-destructive">
                Could not load the values.
              </li>
            )}
            {(opts.data?.options ?? []).map((o) => (
              <li
                key={o.value ?? '__empty'}
                role="option"
                aria-selected={selected.includes(o.value)}
              >
                <label className="flex cursor-pointer items-center gap-2 rounded px-2 py-1 text-sm hover:bg-accent">
                  <input
                    type={multi ? 'checkbox' : 'radio'}
                    name={`opt-${def.id}`}
                    checked={selected.includes(o.value)}
                    onChange={() => toggle(o.value)}
                  />
                  <span className="flex-1 truncate">{o.label}</span>
                  <span className="text-xs text-muted-foreground tabular-nums">{o.count}</span>
                </label>
              </li>
            ))}
          </ul>
          {opts.data?.truncated && (
            <p className="mt-1 px-1 text-xs text-muted-foreground" role="note">
              Showing {opts.data.options.length} of {opts.data.total_distinct} values. Search to
              narrow the list.
            </p>
          )}
          {opts.data && opts.data.options.length === 0 && (
            <p className="px-2 py-1 text-xs text-muted-foreground">No values match.</p>
          )}
        </div>
      )}
    </div>
  )
}

function TextFilter({
  def,
  value,
  onChange,
}: {
  def: FilterDefinition
  value: FilterValue
  onChange: (v: FilterValue) => void
}) {
  return (
    <Input
      aria-labelledby={`flt-${def.id}`}
      placeholder="Contains…"
      value={value.text ?? ''}
      maxLength={200}
      onChange={(e) => onChange({ text: e.target.value })}
    />
  )
}

function RangeFilter({
  def,
  value,
  onChange,
}: {
  def: FilterDefinition
  value: FilterValue
  onChange: (v: FilterValue) => void
}) {
  const date = def.filter_type === 'date_range'
  const range = useFilterOptions({
    worksheetId: def.worksheet_id ?? '',
    columnId: def.column_id,
    mode: 'range',
    enabled: true,
  })
  const [lo, hi] = date ? [value.start ?? '', value.end ?? ''] : [value.min ?? '', value.max ?? '']
  const set = (a: string, b: string) =>
    onChange(date ? { start: a || null, end: b || null } : { min: a || null, max: b || null })
  const problem = rangeProblem(def.filter_type, value)
  const day = (s: string | null | undefined) => (s ? s.slice(0, 10) : undefined)
  return (
    <div className="space-y-1">
      <div className="flex items-center gap-1">
        <Input
          aria-label={`${def.title} ${date ? 'from' : 'minimum'}`}
          type={date ? 'date' : 'number'}
          value={lo}
          min={date ? day(range.data?.min) : undefined}
          max={date ? day(range.data?.max) : undefined}
          placeholder={date ? undefined : (range.data?.min ?? 'min')}
          onChange={(e) => set(e.target.value, hi)}
        />
        <span aria-hidden="true">–</span>
        <Input
          aria-label={`${def.title} ${date ? 'to' : 'maximum'}`}
          type={date ? 'date' : 'number'}
          value={hi}
          min={date ? day(range.data?.min) : undefined}
          max={date ? day(range.data?.max) : undefined}
          placeholder={date ? undefined : (range.data?.max ?? 'max')}
          onChange={(e) => set(lo, e.target.value)}
        />
      </div>
      {problem && (
        <p role="alert" className="text-xs text-destructive">
          {problem}
        </p>
      )}
    </div>
  )
}
