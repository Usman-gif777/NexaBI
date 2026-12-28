import { Label } from '@/components/ui/label'
import { Select } from '@/components/ui/select'
import type { FieldRef } from '@/features/calculations/types'
import { parseRefKey, refKey, type FieldOption } from '@/features/calculations/utils'

interface Props {
  id: string
  label: string
  options: FieldOption[]
  value: FieldRef | undefined
  onChange: (v: FieldRef | undefined) => void
  placeholder?: string
  hideLabel?: boolean
}

/** Always an explicit choice: there is no default selection and nothing is guessed from names. */
export function FieldSelect({
  id,
  label,
  options,
  value,
  onChange,
  placeholder,
  hideLabel,
}: Props) {
  return (
    <div className="min-w-0 space-y-1.5">
      <Label htmlFor={id} className={hideLabel ? 'sr-only' : undefined}>
        {label}
      </Label>
      <Select
        id={id}
        value={value ? refKey(value) : ''}
        onChange={(e) => onChange(parseRefKey(e.target.value))}
      >
        <option value="">{placeholder ?? 'Select a field…'}</option>
        {options.map((o) => (
          <option key={refKey(o.ref)} value={refKey(o.ref)} disabled={!o.usable}>
            {o.name} · {o.type}
            {o.usable ? '' : ' (unusable)'}
          </option>
        ))}
      </Select>
    </div>
  )
}
