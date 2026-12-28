import { useMemo } from 'react'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Label } from '@/components/ui/label'
import { Select } from '@/components/ui/select'
import { useDataSources } from '@/features/data-sources/api'
import { useProjects } from '@/features/projects/api'
import { useWorksheets } from '@/features/worksheets/api'

export interface WorkspaceState {
  projectId: string
  dataSourceId: string
  worksheetIds: string[]
}

export function WorkspaceCard({
  value,
  onChange,
}: {
  value: WorkspaceState
  onChange: (next: WorkspaceState) => void
}) {
  const { projectId, dataSourceId, worksheetIds } = value
  const projects = useProjects()
  const sources = useDataSources(projectId || undefined)
  const sheets = useWorksheets(dataSourceId || undefined)
  const readySheets = useMemo(
    () => (sheets.data ?? []).filter((w) => w.status === 'processed'),
    [sheets.data],
  )
  const setProjectId = (id: string) =>
    onChange({ projectId: id, dataSourceId: '', worksheetIds: [] })
  const setDataSourceId = (id: string) =>
    onChange({ projectId, dataSourceId: id, worksheetIds: [] })
  const setWorksheetIds = (fn: (ids: string[]) => string[]) =>
    onChange({ projectId, dataSourceId, worksheetIds: fn(worksheetIds) })
  return (
    <Card>
      <CardHeader>
        <CardTitle>Workspace</CardTitle>
        <CardDescription>Choose what the AI may see: names and types only.</CardDescription>
      </CardHeader>
      <CardContent className="space-y-3">
        <div className="space-y-1.5">
          <Label htmlFor="ai-project">Project</Label>
          <Select
            id="ai-project"
            value={projectId}
            onChange={(e) => {
              setProjectId(e.target.value)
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
          <Label htmlFor="ai-source">Data source</Label>
          <Select
            id="ai-source"
            value={dataSourceId}
            disabled={!projectId}
            onChange={(e) => {
              setDataSourceId(e.target.value)
            }}
          >
            <option value="">All data sources in the project</option>
            {(sources.data ?? []).map((s) => (
              <option key={s.id} value={s.id}>
                {s.original_filename}
              </option>
            ))}
          </Select>
        </div>
        {dataSourceId && (
          <fieldset className="space-y-1.5">
            <legend className="text-sm font-medium">Worksheets</legend>
            {sheets.isPending && <p className="text-xs text-muted-foreground">Loading…</p>}
            {readySheets.map((w) => (
              <label key={w.id} className="flex items-center gap-2 text-sm">
                <input
                  type="checkbox"
                  checked={worksheetIds.includes(w.id)}
                  onChange={(e) =>
                    setWorksheetIds((ids) =>
                      e.target.checked ? [...ids, w.id] : ids.filter((x) => x !== w.id),
                    )
                  }
                />
                {w.name}
                <span className="text-xs text-muted-foreground">
                  {w.total_rows.toLocaleString()} rows
                </span>
              </label>
            ))}
            <p className="text-xs text-muted-foreground">
              None ticked = the AI is offered the project&apos;s processed worksheets.
            </p>
          </fieldset>
        )}
      </CardContent>
    </Card>
  )
}
