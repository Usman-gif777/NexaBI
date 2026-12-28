import { useState } from 'react'
import { Button } from '@/components/ui/button'
import { Label } from '@/components/ui/label'
import { Select } from '@/components/ui/select'
import { useFieldCatalog } from '@/features/calculations/api'
import { useDataSources } from '@/features/data-sources/api'
import { useWorksheets } from '@/features/worksheets/api'

/** Picks the source worksheet (data source, then worksheet) from the dashboard's project. */
export function WorksheetPicker({
  projectId,
  value,
  onChange,
  idPrefix,
}: {
  projectId: string
  value: string | null
  onChange: (worksheetId: string) => void
  idPrefix: string
}) {
  const [changing, setChanging] = useState(!value)
  const [dsId, setDsId] = useState('')
  const sources = useDataSources(projectId)
  const sheets = useWorksheets(dsId || undefined, Boolean(dsId))
  const current = useFieldCatalog(value ?? '')
  const ready = (sources.data ?? []).filter(
    (d) => d.status === 'processed' || d.status === 'partially_processed',
  )
  if (value && !changing) {
    return (
      <div className="flex flex-wrap items-center justify-between gap-2 text-sm">
        <p>
          <span className="text-muted-foreground">Worksheet: </span>
          <b>{current.data ? current.data.worksheet_name : 'Loading…'}</b>
          {current.data && (
            <span className="text-muted-foreground"> · {current.data.data_source_filename}</span>
          )}
        </p>
        <Button type="button" variant="outline" size="sm" onClick={() => setChanging(true)}>
          Change worksheet
        </Button>
      </div>
    )
  }
  return (
    <div className="grid gap-2 sm:grid-cols-2">
      <div className="space-y-1.5">
        <Label htmlFor={`${idPrefix}-ds`}>Data source</Label>
        <Select id={`${idPrefix}-ds`} value={dsId} onChange={(e) => setDsId(e.target.value)}>
          <option value="">Select a data source…</option>
          {ready.map((d) => (
            <option key={d.id} value={d.id}>
              {d.original_filename}
            </option>
          ))}
        </Select>
      </div>
      <div className="space-y-1.5">
        <Label htmlFor={`${idPrefix}-ws`}>Worksheet</Label>
        <Select
          id={`${idPrefix}-ws`}
          value=""
          disabled={!dsId}
          onChange={(e) => {
            if (e.target.value) {
              onChange(e.target.value)
              setChanging(false)
            }
          }}
        >
          <option value="">Select a worksheet…</option>
          {(sheets.data ?? [])
            .filter((w) => w.status === 'processed')
            .map((w) => (
              <option key={w.id} value={w.id}>
                {w.name}
              </option>
            ))}
        </Select>
      </div>
      {value && (
        <Button
          type="button"
          variant="ghost"
          size="sm"
          className="w-fit"
          onClick={() => setChanging(false)}
        >
          Keep current worksheet
        </Button>
      )}
    </div>
  )
}
