import { useEffect, useRef, useState } from 'react'
import { AlertTriangle, CheckCircle2, Download, Loader2, RotateCcw } from 'lucide-react'
import { Button } from '@/components/ui/button'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { Label } from '@/components/ui/label'
import { Select } from '@/components/ui/select'
import { ApiError } from '@/lib/api-client'
import { downloadExport, formatBytes, useCreateExport } from '@/features/exports/api'
import type {
  ExportFormat,
  ExportRecord,
  ExportRequest,
  ExportScope,
  ExportTheme,
  Orientation,
  Paper,
  ReportLayout,
} from '@/features/exports/types'
import type { DashboardModel } from '@/features/dashboards/types'

const FORMATS: { value: ExportFormat; label: string }[] = [
  { value: 'pdf', label: 'PDF document' },
  { value: 'png', label: 'PNG image' },
  { value: 'pptx', label: 'PowerPoint (.pptx)' },
  { value: 'xlsx', label: 'Excel workbook (.xlsx)' },
  { value: 'csv', label: 'CSV (one widget)' },
]

interface Props {
  /** The SAVED dashboard. Exports always render the saved version, never an unsaved draft. */
  dashboard: DashboardModel
  /** The page the viewer is looking at, used as the default selection. */
  activePageId: string
  dirty: boolean
  onClose: () => void
}

function Field({ id, label, children }: { id: string; label: string; children: React.ReactNode }) {
  return (
    <div className="space-y-1.5">
      <Label htmlFor={id}>{label}</Label>
      {children}
    </div>
  )
}

export function ExportDialog({ dashboard, activePageId, dirty, onClose }: Props) {
  const pages = dashboard.pages
  const activeSaved = pages.find((p) => p.id === activePageId) ?? pages[0]
  const [format, setFormat] = useState<ExportFormat>('pdf')
  const [chosenScope, setScope] = useState<ExportScope>('dashboard')
  const [pageId, setPageId] = useState(activeSaved?.id ?? '')
  const [widgetId, setWidgetId] = useState('')
  const [layout, setLayout] = useState<ReportLayout>('standard')
  const [orientation, setOrientation] = useState<Orientation>('landscape')
  const [paper, setPaper] = useState<Paper>('a4')
  const [theme, setTheme] = useState<ExportTheme>('light')
  const [scale, setScale] = useState<1 | 2 | 3>(2)
  const [titleSlide, setTitleSlide] = useState(true)
  const [summarySlide, setSummarySlide] = useState(true)
  const [csvData, setCsvData] = useState<'displayed' | 'underlying'>('displayed')
  const [result, setResult] = useState<{
    sig: string
    record: ExportRecord | null
    error: string | null
  } | null>(null)
  const [saveError, setSaveError] = useState<string | null>(null)
  const run = useRef(0)
  const create = useCreateExport(dashboard.id)
  const working = create.isPending

  // A CSV file holds exactly one widget, so its scope is fixed.
  const scope = format === 'csv' ? 'widget' : chosenScope
  const widgets = pages.flatMap((p) => p.widgets.map((w) => ({ ...w, page: p.name })))
  const effectiveWidget = widgetId || widgets[0]?.id || ''

  const sig = [
    format,
    scope,
    pageId,
    effectiveWidget,
    layout,
    orientation,
    paper,
    theme,
    scale,
  ].join('|')
  const [now, setNow] = useState(0)
  const [startedAt, setStartedAt] = useState(0)
  useEffect(() => {
    if (!working) return
    const t = setInterval(() => setNow(Date.now()), 1000)
    return () => clearInterval(t)
  }, [working])
  const elapsed = working ? Math.max(0, Math.floor((now - startedAt) / 1000)) : 0

  function start() {
    const body: ExportRequest = {
      format,
      scope,
      expected_version: dashboard.config_version,
      theme,
      layout,
      orientation,
      paper,
      scale,
      ...(format === 'pptx'
        ? { include_title_slide: titleSlide, include_summary_slide: summarySlide }
        : {}),
      ...(format === 'csv' ? { csv_data: csvData } : {}),
      ...(scope === 'pages' ? { page_ids: [pageId] } : {}),
      ...(scope === 'widget' ? { widget_id: effectiveWidget } : {}),
    }
    const mine = ++run.current
    const t0 = Date.now()
    setStartedAt(t0)
    setNow(t0)
    setResult(null)
    setSaveError(null)
    create.mutate(body, {
      onSuccess: (r) => {
        if (mine !== run.current) return // stopped waiting; the file just expires
        setResult({
          sig,
          record: r,
          error: r.status === 'failed' ? (r.error_message ?? 'The export failed.') : null,
        })
      },
      onError: (e) => {
        if (mine !== run.current) return
        setResult({
          sig,
          record: null,
          error: e instanceof ApiError ? e.message : 'The export failed.',
        })
      },
    })
  }

  async function saveFile(record: ExportRecord) {
    setSaveError(null)
    try {
      await downloadExport(record)
    } catch (e) {
      setSaveError(
        e instanceof ApiError && (e.status === 404 || e.status === 410)
          ? 'This file is no longer available (exports expire). Export again.'
          : e instanceof ApiError
            ? e.message
            : 'The download failed. Try again.',
      )
    }
  }

  function stopWaiting() {
    run.current++
    create.reset()
  }

  // A result only counts for the options it was made with: never offer a mismatching download.
  const current = result && result.sig === sig ? result : null
  const error = current?.error ?? null
  const noWidgets = scope === 'widget' && widgets.length === 0
  const done = current?.record?.status === 'completed' ? current.record : null

  return (
    <Dialog open onOpenChange={(o) => !o && onClose()}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Export dashboard</DialogTitle>
          <DialogDescription>
            Exports use the saved version (v{dashboard.config_version}) of this dashboard and its
            saved filters, calculated by the NexaBI engine. No AI is involved.
          </DialogDescription>
        </DialogHeader>

        {dirty && (
          <p
            role="alert"
            className="flex items-start gap-2 rounded-lg border border-warning/40 bg-warning/10 px-3 py-2 text-sm"
          >
            <AlertTriangle className="mt-0.5 size-4 shrink-0" />
            You have unsaved changes. They will NOT be included — save first to export them.
          </p>
        )}

        <div className="grid gap-3 sm:grid-cols-2">
          <Field id="exp-format" label="Format">
            <Select
              id="exp-format"
              value={format}
              disabled={working}
              onChange={(e) => setFormat(e.target.value as ExportFormat)}
            >
              {FORMATS.map((f) => (
                <option key={f.value} value={f.value}>
                  {f.label}
                </option>
              ))}
            </Select>
          </Field>
          <Field id="exp-scope" label="What to export">
            <Select
              id="exp-scope"
              value={scope}
              disabled={working || format === 'csv'}
              onChange={(e) => setScope(e.target.value as ExportScope)}
            >
              <option value="dashboard">Whole dashboard</option>
              <option value="pages">One page</option>
              <option value="widget">One widget</option>
            </Select>
          </Field>
          {scope === 'pages' && (
            <Field id="exp-page" label="Page">
              <Select
                id="exp-page"
                value={pageId}
                disabled={working}
                onChange={(e) => setPageId(e.target.value)}
              >
                {pages.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.name}
                  </option>
                ))}
              </Select>
            </Field>
          )}
          {scope === 'widget' && (
            <Field id="exp-widget" label="Widget">
              <Select
                id="exp-widget"
                value={effectiveWidget}
                disabled={working}
                onChange={(e) => setWidgetId(e.target.value)}
              >
                {widgets.map((w) => (
                  <option key={w.id} value={w.id}>
                    {w.title} ({w.page})
                  </option>
                ))}
              </Select>
            </Field>
          )}
          {format === 'pdf' && (
            <>
              <Field id="exp-layout" label="Layout">
                <Select
                  id="exp-layout"
                  value={layout}
                  disabled={working}
                  onChange={(e) => setLayout(e.target.value as ReportLayout)}
                >
                  <option value="standard">Standard</option>
                  <option value="executive">Executive (cover + KPIs first)</option>
                  <option value="compact">Compact</option>
                </Select>
              </Field>
              <Field id="exp-orientation" label="Orientation">
                <Select
                  id="exp-orientation"
                  value={orientation}
                  disabled={working}
                  onChange={(e) => setOrientation(e.target.value as Orientation)}
                >
                  <option value="landscape">Landscape</option>
                  <option value="portrait">Portrait</option>
                </Select>
              </Field>
              <Field id="exp-paper" label="Paper size">
                <Select
                  id="exp-paper"
                  value={paper}
                  disabled={working}
                  onChange={(e) => setPaper(e.target.value as Paper)}
                >
                  <option value="a4">A4</option>
                  <option value="letter">US Letter</option>
                </Select>
              </Field>
            </>
          )}
          {format === 'png' && (
            <Field id="exp-scale" label="Resolution">
              <Select
                id="exp-scale"
                value={scale}
                disabled={working}
                onChange={(e) => setScale(Number(e.target.value) as 1 | 2 | 3)}
              >
                <option value={1}>1x (1280 px wide)</option>
                <option value={2}>2x (2560 px wide)</option>
                <option value={3}>3x (3840 px wide)</option>
              </Select>
            </Field>
          )}
          {(format === 'pdf' || format === 'png' || format === 'pptx') && (
            <Field id="exp-theme" label="Theme">
              <Select
                id="exp-theme"
                value={theme}
                disabled={working}
                onChange={(e) => setTheme(e.target.value as ExportTheme)}
              >
                <option value="light">Light</option>
                <option value="dark">Dark</option>
              </Select>
            </Field>
          )}
          {format === 'csv' && (
            <Field id="exp-csvdata" label="Data">
              <Select
                id="exp-csvdata"
                value={csvData}
                disabled={working}
                onChange={(e) => setCsvData(e.target.value as 'displayed' | 'underlying')}
              >
                <option value="displayed">Displayed (as formatted on the dashboard)</option>
                <option value="underlying">Underlying (unformatted calculated values)</option>
              </Select>
            </Field>
          )}
          {format === 'pptx' && (
            <div className="flex flex-col justify-end gap-2 text-sm">
              <label className="flex items-center gap-2">
                <input
                  type="checkbox"
                  checked={titleSlide}
                  disabled={working}
                  onChange={(e) => setTitleSlide(e.target.checked)}
                />
                Title slide
              </label>
              <label className="flex items-center gap-2">
                <input
                  type="checkbox"
                  checked={summarySlide}
                  disabled={working}
                  onChange={(e) => setSummarySlide(e.target.checked)}
                />
                Summary slide
              </label>
            </div>
          )}
        </div>
        {format === 'png' && scope !== 'widget' && pages.length > 1 && scope === 'dashboard' && (
          <p className="text-xs text-muted-foreground">
            A multi-page dashboard is delivered as a ZIP with one PNG per page.
          </p>
        )}

        <p className="text-xs text-muted-foreground" data-testid="format-note">
          {format === 'pptx' &&
            'Charts are native, editable PowerPoint charts where possible; a chart that cannot be drawn natively is inserted as a picture and labelled as such.'}
          {format === 'xlsx' &&
            'Contains the calculated aggregates and table rows shown on the dashboard — not the source records.'}
          {format === 'csv' &&
            'One widget: its calculated aggregates or table rows — not the source records. UTF-8 with BOM.'}
        </p>
        <div aria-live="polite" className="min-h-6 text-sm">
          {working && (
            <p className="flex items-center gap-2" role="status">
              <Loader2 className="size-4 animate-spin" /> Generating… {elapsed}s. Large dashboards
              can take a while.
            </p>
          )}
          {saveError && !working && (
            <p role="alert" className="flex items-start gap-2 text-destructive">
              <AlertTriangle className="mt-0.5 size-4 shrink-0" /> {saveError}
            </p>
          )}
          {error && !working && (
            <p role="alert" className="flex items-start gap-2 text-destructive">
              <AlertTriangle className="mt-0.5 size-4 shrink-0" /> {error}
            </p>
          )}
          {done && !working && (
            <p role="status" className="flex items-start gap-2">
              <CheckCircle2 className="mt-0.5 size-4 shrink-0 text-success" />
              <span>
                Ready: {done.filename} ({formatBytes(done.size_bytes)}) — {done.scope_label}, saved
                version v{done.dashboard_version}. The link expires{' '}
                {new Date(done.expires_at).toLocaleTimeString()}.
              </span>
            </p>
          )}
        </div>

        <DialogFooter>
          <Button variant="outline" onClick={onClose}>
            Close
          </Button>
          {working ? (
            <Button variant="outline" onClick={stopWaiting}>
              Stop waiting
            </Button>
          ) : done ? (
            <Button onClick={() => void saveFile(done)}>
              <Download className="size-4" /> Download
            </Button>
          ) : (
            <Button onClick={start} disabled={noWidgets || pages.length === 0}>
              {error ? <RotateCcw className="size-4" /> : null} {error ? 'Retry' : 'Export'}
            </Button>
          )}
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}
