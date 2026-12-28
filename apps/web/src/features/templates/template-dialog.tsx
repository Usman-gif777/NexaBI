import { useMemo, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { ApiError } from '@/lib/api-client'
import { toast } from '@/lib/toast-store'
import { Button } from '@/components/ui/button'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { Label } from '@/components/ui/label'
import { Select } from '@/components/ui/select'
import { useDataSources } from '@/features/data-sources/api'
import { useProjects } from '@/features/projects/api'
import { useWorksheetColumns, useWorksheets } from '@/features/worksheets/api'
import {
  KIND_TYPES,
  useApplyTemplate,
  useTemplatePreview,
  type DashboardTemplate,
  type TemplatePreview,
} from '@/features/templates/api'

export function TemplateDialog({
  template,
  onClose,
}: {
  template: DashboardTemplate | null
  onClose: () => void
}) {
  const navigate = useNavigate()
  const [projectId, setProjectId] = useState('')
  const [dataSourceId, setDataSourceId] = useState('')
  const [worksheetId, setWorksheetId] = useState('')
  const [mapping, setMapping] = useState<Record<string, string>>({})
  const [preview, setPreview] = useState<TemplatePreview | null>(null)
  const [error, setError] = useState<string | null>(null)

  const open = template !== null
  const projects = useProjects()
  const sources = useDataSources(projectId || undefined)
  const sheets = useWorksheets(dataSourceId || undefined, open)
  const columns = useWorksheetColumns(worksheetId || undefined)
  const previewMut = useTemplatePreview()
  const applyMut = useApplyTemplate()

  const usableSheets = useMemo(
    () => (sheets.data ?? []).filter((w) => w.status === 'processed' && !w.is_hidden),
    [sheets.data],
  )
  const processedSources = (sources.data ?? []).filter((d) => d.status === 'processed')

  if (!template) return null
  const body = { project_id: projectId, worksheet_id: worksheetId, mapping: clean(mapping) }
  const missingRequired = template.slots.some((s) => s.required && !mapping[s.key])
  const ready = Boolean(projectId && worksheetId) && !missingRequired

  const fail = (e: unknown) => setError(e instanceof ApiError ? e.message : 'Something went wrong.')

  return (
    <Dialog open onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="max-h-[90vh] overflow-y-auto sm:max-w-xl">
        <DialogHeader>
          <DialogTitle>Use the {template.name} template</DialogTitle>
          <DialogDescription>
            Choose your data, then pick which of your columns fills each slot. A new draft dashboard
            is built from your own data only.
          </DialogDescription>
        </DialogHeader>

        <div className="space-y-3">
          <Field label="Project" id="tpl-project">
            <Select
              id="tpl-project"
              value={projectId}
              onChange={(e) => {
                setProjectId(e.target.value)
                setDataSourceId('')
                setWorksheetId('')
                setMapping({})
                setPreview(null)
              }}
            >
              <option value="">Select a project…</option>
              {(projects.data ?? []).map((p) => (
                <option key={p.id} value={p.id}>
                  {p.name}
                </option>
              ))}
            </Select>
          </Field>
          {projectId && (
            <Field label="Data source (Excel file)" id="tpl-source">
              <Select
                id="tpl-source"
                value={dataSourceId}
                onChange={(e) => {
                  setDataSourceId(e.target.value)
                  setWorksheetId('')
                  setMapping({})
                  setPreview(null)
                }}
              >
                <option value="">Select a file…</option>
                {processedSources.map((d) => (
                  <option key={d.id} value={d.id}>
                    {d.original_filename}
                  </option>
                ))}
              </Select>
              {sources.data && processedSources.length === 0 && (
                <p className="mt-1 text-xs text-muted-foreground">
                  This project has no processed file yet. Upload and process an Excel file first.
                </p>
              )}
            </Field>
          )}
          {dataSourceId && (
            <Field label="Worksheet" id="tpl-sheet">
              <Select
                id="tpl-sheet"
                value={worksheetId}
                onChange={(e) => {
                  setWorksheetId(e.target.value)
                  setMapping({})
                  setPreview(null)
                }}
              >
                <option value="">Select a worksheet…</option>
                {usableSheets.map((w) => (
                  <option key={w.id} value={w.id}>
                    {w.name}
                  </option>
                ))}
              </Select>
            </Field>
          )}

          {worksheetId && columns.data && (
            <div className="space-y-3 rounded-md border p-3">
              <p className="text-sm font-medium">Match your columns</p>
              {template.slots.map((s) => {
                const options = columns.data.filter((c) =>
                  KIND_TYPES[s.kind].includes(c.inferred_type),
                )
                return (
                  <Field
                    key={s.key}
                    label={s.label + (s.required ? ' *' : '')}
                    id={`slot-${s.key}`}
                  >
                    <Select
                      id={`slot-${s.key}`}
                      value={mapping[s.key] ?? ''}
                      onChange={(e) => {
                        setMapping({ ...mapping, [s.key]: e.target.value })
                        setPreview(null)
                      }}
                    >
                      <option value="">{s.required ? 'Choose a column…' : 'Not used'}</option>
                      {options.map((c) => (
                        <option key={c.id} value={c.id}>
                          {c.display_name}
                        </option>
                      ))}
                    </Select>
                    <p className="mt-1 text-xs text-muted-foreground">
                      {s.help} Accepts {s.kind} columns.
                      {options.length === 0 && ' This worksheet has none.'}
                    </p>
                  </Field>
                )
              })}
            </div>
          )}

          {preview && (
            <div
              className="rounded-md border bg-muted/40 p-3 text-sm"
              data-testid="template-preview"
            >
              <p className="font-medium">
                This will create {preview.kpis.length} KPI card(s) and {preview.charts.length}{' '}
                chart(s):
              </p>
              <ul className="mt-1 list-disc pl-5">
                {[...preview.kpis, ...preview.charts].map((i) => (
                  <li key={i.kind + i.title}>{i.title}</li>
                ))}
              </ul>
              {preview.skipped.length > 0 && (
                <>
                  <p className="mt-2 font-medium">Skipped (nothing is invented):</p>
                  <ul className="mt-1 list-disc pl-5 text-muted-foreground">
                    {preview.skipped.map((i) => (
                      <li key={i.kind + i.title}>
                        {i.title} — {i.reason}
                      </li>
                    ))}
                  </ul>
                </>
              )}
            </div>
          )}
          {error && (
            <p role="alert" className="text-sm text-destructive">
              {error}
            </p>
          )}
        </div>

        <div className="mt-2 flex justify-end gap-2">
          <Button variant="outline" onClick={onClose}>
            Cancel
          </Button>
          <Button
            variant="outline"
            disabled={!ready || previewMut.isPending}
            onClick={() => {
              setError(null)
              previewMut.mutate({ id: template.id, body }, { onSuccess: setPreview, onError: fail })
            }}
          >
            Preview
          </Button>
          <Button
            disabled={!ready || applyMut.isPending}
            onClick={() => {
              setError(null)
              applyMut.mutate(
                { id: template.id, body },
                {
                  onSuccess: (d) => {
                    toast.success('Draft dashboard created from the template.')
                    onClose()
                    navigate(`/dashboards/${d.id}`)
                  },
                  onError: fail,
                },
              )
            }}
          >
            Create dashboard
          </Button>
        </div>
      </DialogContent>
    </Dialog>
  )
}

function clean(m: Record<string, string>): Record<string, string> {
  return Object.fromEntries(Object.entries(m).filter(([, v]) => v))
}

function Field({ label, id, children }: { label: string; id: string; children: React.ReactNode }) {
  return (
    <div className="space-y-1">
      <Label htmlFor={id}>{label}</Label>
      {children}
    </div>
  )
}
