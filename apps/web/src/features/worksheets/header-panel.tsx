import { useState } from 'react'
import { AlertTriangle, CheckCircle2 } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { useHeaderDetection, useUpdateHeader } from '@/features/worksheets/api'
import type { Worksheet } from '@/features/worksheets/types'
import { ApiError } from '@/lib/api-client'
import { toast } from '@/lib/toast-store'

/** Shows the header decision, its confidence and alternatives, and lets the user override it. */
export function HeaderPanel({ worksheet }: { worksheet: Worksheet }) {
  const { data } = useHeaderDetection(worksheet.id)
  const update = useUpdateHeader()
  const [open, setOpen] = useState(false)
  const [choice, setChoice] = useState<number | null>(null)

  const row = worksheet.header_row
  const needs = worksheet.needs_header_confirmation
  const conf = worksheet.header_confidence
  const selected = choice ?? row ?? 0

  const apply = (headerRow: number | null) =>
    update.mutate(
      { id: worksheet.id, headerRow },
      {
        onSuccess: () => {
          setOpen(false)
          setChoice(null)
          toast.success(
            headerRow === null ? 'Using automatic header detection.' : 'Header row updated.',
          )
        },
        onError: (e) =>
          toast.error(e instanceof ApiError ? e.message : 'Could not update the header row.'),
      },
    )

  const description =
    row === 0
      ? 'No header row: columns are named by their sheet letters.'
      : `Header is on row ${row}${worksheet.header_source === 'manual' ? ' (chosen by you)' : ' (detected)'}.`

  return (
    <section
      aria-label="Header row"
      className={`rounded-lg border px-4 py-3 text-sm ${needs ? 'border-warning/50 bg-warning/10' : ''}`}
    >
      <div className="flex flex-wrap items-center gap-3">
        {needs ? (
          <AlertTriangle className="size-4 text-warning" />
        ) : (
          <CheckCircle2 className="size-4 text-success" />
        )}
        <p className="min-w-0 flex-1">
          <span className="font-medium">{description}</span>{' '}
          {worksheet.header_source === 'detected' && conf !== null && (
            <span className="text-muted-foreground">Confidence {Math.round(conf * 100)}%.</span>
          )}
          {needs && <span> Please confirm this is correct.</span>}
        </p>
        {needs && !open && (
          <Button
            size="sm"
            variant="outline"
            disabled={update.isPending}
            onClick={() => apply(row ?? 0)}
          >
            Confirm
          </Button>
        )}
        <Button size="sm" variant="ghost" onClick={() => setOpen((o) => !o)} aria-expanded={open}>
          {open ? 'Close' : 'Change header row'}
        </Button>
      </div>

      {open && (
        <div className="mt-3 space-y-3 border-t pt-3">
          <fieldset className="space-y-2">
            <legend className="mb-1 text-xs text-muted-foreground">
              Choose the row that holds the column names
            </legend>
            {(data?.candidates ?? []).map((c) => (
              <label
                key={c.row}
                className="flex cursor-pointer items-start gap-3 rounded-md border p-2 hover:bg-muted/50"
              >
                <input
                  type="radio"
                  name={`header-${worksheet.id}`}
                  className="mt-1"
                  checked={selected === c.row}
                  onChange={() => setChoice(c.row)}
                />
                <span className="min-w-0">
                  <span className="font-medium">
                    {c.row === 0 ? 'No header row' : `Row ${c.row}`}
                  </span>{' '}
                  <span className="text-xs text-muted-foreground">score {c.score.toFixed(2)}</span>
                  <span className="block truncate text-muted-foreground">
                    {c.preview.filter(Boolean).join(' · ') || '(empty)'}
                  </span>
                  {c.reasons.length > 0 && (
                    <span className="block text-xs text-muted-foreground">
                      {c.reasons.join('; ')}
                    </span>
                  )}
                </span>
              </label>
            ))}
          </fieldset>
          <div className="flex items-center gap-2">
            <label htmlFor={`header-row-${worksheet.id}`} className="text-xs text-muted-foreground">
              Or enter any row number (0 = no header)
            </label>
            <Input
              id={`header-row-${worksheet.id}`}
              type="number"
              min={0}
              className="h-8 w-24"
              value={choice ?? ''}
              onChange={(e) =>
                setChoice(
                  e.target.value === '' ? null : Math.max(0, Math.floor(Number(e.target.value))),
                )
              }
            />
          </div>
          <div className="flex flex-wrap gap-2">
            <Button size="sm" disabled={update.isPending} onClick={() => apply(selected)}>
              Apply and reprocess
            </Button>
            {worksheet.header_source === 'manual' && (
              <Button
                size="sm"
                variant="outline"
                disabled={update.isPending}
                onClick={() => apply(null)}
              >
                Back to automatic
              </Button>
            )}
          </div>
        </div>
      )}
    </section>
  )
}
