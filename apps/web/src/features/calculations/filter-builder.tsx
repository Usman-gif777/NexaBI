import { Plus, X } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Select } from '@/components/ui/select'
import { FieldSelect } from '@/features/calculations/field-select'
import type { DraftCondition } from '@/features/calculations/filter-utils'
import type { FilterCondition } from '@/features/calculations/types'
import {
  NO_VALUE_OPERATORS,
  OPERATOR_LABELS,
  refKey,
  type FieldOption,
} from '@/features/calculations/utils'

function inputType(type: string): string {
  if (type === 'date' || type === 'datetime') return 'date'
  if (['integer', 'decimal', 'currency', 'percentage', 'measure'].includes(type)) return 'number'
  return 'text'
}

interface Props {
  options: FieldOption[]
  logic: 'and' | 'or'
  onLogic: (l: 'and' | 'or') => void
  drafts: DraftCondition[]
  onChange: (d: DraftCondition[]) => void
}

export function FilterBuilder({ options, logic, onLogic, drafts, onChange }: Props) {
  const update = (key: number, cond: Partial<FilterCondition>) =>
    onChange(drafts.map((d) => (d.key === key ? { ...d, cond } : d)))
  const next = drafts.reduce((m, d) => Math.max(m, d.key), 0) + 1
  const filterable = options.filter((o) => o.usable && o.operators.length > 0)

  return (
    <fieldset className="space-y-3">
      <legend className="text-sm font-medium">Filters</legend>
      {drafts.length === 0 && (
        <p className="text-sm text-muted-foreground">
          No filters. All rows of the worksheet are used.
        </p>
      )}
      {drafts.length > 1 && (
        <div className="max-w-xs">
          <label htmlFor="filter-logic" className="sr-only">
            Combine conditions with
          </label>
          <Select
            id="filter-logic"
            value={logic}
            onChange={(e) => onLogic(e.target.value as 'and' | 'or')}
          >
            <option value="and">Match ALL conditions (AND)</option>
            <option value="or">Match ANY condition (OR)</option>
          </Select>
        </div>
      )}
      {drafts.map((d, i) => {
        const opt = filterable.find((o) => d.cond.field && refKey(o.ref) === refKey(d.cond.field))
        const op = d.cond.operator
        const needsValue = op ? !NO_VALUE_OPERATORS.has(op) : false
        const t = opt ? inputType(opt.type) : 'text'
        return (
          <div
            key={d.key}
            className="grid gap-2 rounded-lg border bg-muted/30 p-3 sm:grid-cols-[1fr_1fr_1fr_auto]"
          >
            <FieldSelect
              id={`filter-field-${d.key}`}
              label={`Filter ${i + 1} field`}
              options={filterable}
              value={d.cond.field}
              onChange={(f) => update(d.key, { field: f, operator: undefined, value: undefined })}
            />
            <div className="space-y-1.5">
              <label htmlFor={`filter-op-${d.key}`} className="text-sm font-medium">
                Filter {i + 1} operator
              </label>
              <Select
                id={`filter-op-${d.key}`}
                disabled={!opt}
                value={op ?? ''}
                onChange={(e) =>
                  update(d.key, {
                    ...d.cond,
                    operator: e.target.value || undefined,
                    value: undefined,
                  })
                }
              >
                <option value="">Operator…</option>
                {(opt?.operators ?? []).map((o) => (
                  <option key={o} value={o}>
                    {OPERATOR_LABELS[o] ?? o}
                  </option>
                ))}
              </Select>
            </div>
            <div className="space-y-1.5">
              <label htmlFor={`filter-value-${d.key}`} className="text-sm font-medium">
                Filter {i + 1} value
              </label>
              <div className="flex gap-2">
                <Input
                  id={`filter-value-${d.key}`}
                  type={t}
                  disabled={!needsValue}
                  value={String(d.cond.value ?? '')}
                  onChange={(e) => update(d.key, { ...d.cond, value: e.target.value })}
                />
                {op === 'between' && (
                  <Input
                    aria-label={`Filter ${i + 1} upper value`}
                    type={t}
                    value={String(d.cond.value_to ?? '')}
                    onChange={(e) => update(d.key, { ...d.cond, value_to: e.target.value })}
                  />
                )}
              </div>
            </div>
            <Button
              type="button"
              variant="ghost"
              size="icon"
              className="self-end"
              aria-label={`Remove filter ${i + 1}`}
              onClick={() => onChange(drafts.filter((x) => x.key !== d.key))}
            >
              <X />
            </Button>
          </div>
        )
      })}
      <Button
        type="button"
        variant="outline"
        size="sm"
        onClick={() => onChange([...drafts, { key: next, cond: {} }])}
      >
        <Plus /> Add filter
      </Button>
    </fieldset>
  )
}
