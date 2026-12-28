import { useState } from 'react'
import { Check, Eye, Loader2, Pencil, Save, Trash2 } from 'lucide-react'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Select } from '@/components/ui/select'
import { Textarea } from '@/components/ui/textarea'
import {
  useDeleteMeasure,
  useMeasurePreview,
  useMeasureValidate,
  useSaveMeasure,
} from '@/features/calculations/api'
import type { FormatType, Measure, MeasurePreview, Validation } from '@/features/calculations/types'
import { ConfirmDelete } from '@/features/calculations/confirm-delete'
import { describeError } from '@/features/calculations/utils'
import { toast } from '@/lib/toast-store'

export function MeasureBuilder({
  worksheetId,
  measures,
}: {
  worksheetId: string
  measures: Measure[]
}) {
  const [editing, setEditing] = useState<Measure | null>(null)
  const [name, setName] = useState('')
  const [description, setDescription] = useState('')
  const [expression, setExpression] = useState('')
  const [format, setFormat] = useState<FormatType>('number')
  const [validation, setValidation] = useState<Validation | null>(null)
  const [preview, setPreview] = useState<MeasurePreview | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [toDelete, setToDelete] = useState<Measure | null>(null)

  const validate = useMeasureValidate(worksheetId)
  const previewM = useMeasurePreview(worksheetId)
  const save = useSaveMeasure(worksheetId)
  const del = useDeleteMeasure(worksheetId)

  const body = () => ({
    expression,
    name: name.trim() || undefined,
    ...(editing ? { exclude_measure_id: editing.id } : {}),
  })
  const reset = () => {
    setEditing(null)
    setName('')
    setDescription('')
    setExpression('')
    setFormat('number')
    setValidation(null)
    setPreview(null)
    setError(null)
  }
  const edit = (m: Measure) => {
    setEditing(m)
    setName(m.name)
    setDescription(m.description ?? '')
    setExpression(m.expression)
    setFormat(m.format_type)
    setValidation(null)
    setPreview(null)
    setError(null)
  }

  return (
    <div className="space-y-6">
      <form
        className="space-y-4"
        onSubmit={(e) => {
          e.preventDefault()
          setError(null)
          save.mutate(
            {
              id: editing?.id,
              body: { name, description: description || null, expression, format_type: format },
            },
            {
              onSuccess: () => {
                toast.success(`Saved measure “${name}”.`)
                reset()
              },
              onError: (err) => setError(describeError(err)),
            },
          )
        }}
      >
        <h3 className="text-sm font-semibold">
          {editing ? `Edit “${editing.name}”` : 'New calculated measure'}
        </h3>
        <div className="grid gap-3 sm:grid-cols-2">
          <div className="space-y-1.5">
            <Label htmlFor="measure-name">Measure name</Label>
            <Input
              id="measure-name"
              value={name}
              onChange={(e) => setName(e.target.value)}
              maxLength={120}
            />
          </div>
          <div className="space-y-1.5">
            <Label htmlFor="measure-format">Format</Label>
            <Select
              id="measure-format"
              value={format}
              onChange={(e) => setFormat(e.target.value as FormatType)}
            >
              <option value="number">Number</option>
              <option value="currency">Currency</option>
              <option value="percentage">Percentage</option>
            </Select>
          </div>
        </div>
        <div className="space-y-1.5">
          <Label htmlFor="measure-expression">Expression</Label>
          <Textarea
            id="measure-expression"
            className="font-mono"
            rows={3}
            value={expression}
            placeholder="[Field A] - [Field B]"
            onChange={(e) => {
              setExpression(e.target.value)
              setValidation(null)
              setPreview(null)
            }}
          />
          <p className="text-xs text-muted-foreground">
            Use [Field Name] for numeric fields or other measures, numbers, + - * / and parentheses.
            Applied row by row. An empty input gives an empty result, never 0.
          </p>
        </div>
        <div className="space-y-1.5">
          <Label htmlFor="measure-description">Description (optional)</Label>
          <Input
            id="measure-description"
            value={description}
            onChange={(e) => setDescription(e.target.value)}
          />
        </div>

        <div className="flex flex-wrap gap-2">
          <Button
            type="button"
            variant="outline"
            disabled={!expression.trim() || validate.isPending}
            onClick={() =>
              validate.mutate(body(), {
                onSuccess: setValidation,
                onError: (e) => setError(describeError(e)),
              })
            }
          >
            {validate.isPending ? <Loader2 className="animate-spin" /> : <Check />} Validate
          </Button>
          <Button
            type="button"
            variant="outline"
            disabled={!expression.trim() || previewM.isPending}
            onClick={() =>
              previewM.mutate(body(), {
                onSuccess: (p) => {
                  setPreview(p)
                  setValidation(p.validation)
                },
                onError: (e) => setError(describeError(e)),
              })
            }
          >
            {previewM.isPending ? <Loader2 className="animate-spin" /> : <Eye />} Preview
          </Button>
          <Button type="submit" disabled={!name.trim() || !expression.trim() || save.isPending}>
            {save.isPending ? <Loader2 className="animate-spin" /> : <Save />}{' '}
            {editing ? 'Save changes' : 'Save measure'}
          </Button>
          {editing && (
            <Button type="button" variant="ghost" onClick={reset}>
              Cancel
            </Button>
          )}
        </div>

        {validation?.valid && (
          <p role="status" className="text-sm text-success">
            Expression is valid.
          </p>
        )}
        {validation && !validation.valid && (
          <ul
            role="alert"
            className="space-y-1 rounded-md border border-destructive/30 bg-destructive/5 px-3 py-2 text-sm"
          >
            {validation.errors.map((m) => (
              <li key={m}>{m}</li>
            ))}
          </ul>
        )}
        {error && (
          <p
            role="alert"
            className="rounded-md border border-destructive/30 bg-destructive/5 px-3 py-2 text-sm"
          >
            {error}
          </p>
        )}
      </form>

      {preview?.validation.valid && (
        <section aria-label="Measure preview" className="space-y-2">
          <p className="text-sm">
            {preview.rows_evaluated} rows evaluated · {preview.rows_with_result} with a result ·{' '}
            {preview.rows_null_result} empty · {preview.rows_division_by_zero} divide by zero
          </p>
          <div className="overflow-x-auto rounded-md border">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b text-left text-muted-foreground">
                  <th className="px-3 py-2">Row</th>
                  <th className="px-3 py-2">Inputs</th>
                  <th className="px-3 py-2">Result</th>
                </tr>
              </thead>
              <tbody>
                {preview.sample_rows.map((r) => (
                  <tr key={r.row_number} className="border-b last:border-0">
                    <td className="px-3 py-2 tabular-nums">{r.row_number}</td>
                    <td className="px-3 py-2">
                      {Object.entries(r.inputs)
                        .map(([k, v]) => `${k}: ${v ?? 'empty'}`)
                        .join(' · ')}
                    </td>
                    <td className="px-3 py-2 tabular-nums">
                      {r.result ?? '—'}{' '}
                      {r.note && <span className="text-muted-foreground">({r.note})</span>}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {preview.warnings.map((w) => (
            <p key={w.code} className="text-sm text-muted-foreground">
              {w.message}
            </p>
          ))}
        </section>
      )}

      <section aria-label="Saved measures" className="space-y-2">
        <h3 className="text-sm font-semibold">Saved measures ({measures.length})</h3>
        {measures.length === 0 && (
          <p className="text-sm text-muted-foreground">No calculated measures yet.</p>
        )}
        <ul className="space-y-2">
          {measures.map((m) => (
            <li
              key={m.id}
              className="flex flex-wrap items-center justify-between gap-2 rounded-md border p-3"
            >
              <div className="min-w-0">
                <p className="font-medium">
                  {m.name} {m.issues.length > 0 && <Badge variant="warning">Needs attention</Badge>}
                </p>
                <p className="font-mono text-xs break-words text-muted-foreground">
                  {m.expression}
                </p>
                {m.issues.map((i) => (
                  <p key={i} className="text-xs text-destructive">
                    {i}
                  </p>
                ))}
              </div>
              <div className="flex gap-1">
                <Button
                  variant="ghost"
                  size="icon"
                  aria-label={`Edit ${m.name}`}
                  onClick={() => edit(m)}
                >
                  <Pencil />
                </Button>
                <Button
                  variant="ghost"
                  size="icon"
                  aria-label={`Delete ${m.name}`}
                  onClick={() => {
                    del.reset()
                    setToDelete(m)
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
        title="Delete measure?"
        description={`“${toDelete?.name ?? ''}” will be permanently deleted. Measures used by other measures or KPIs cannot be deleted.`}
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
