import { useMemo, useState } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import { LayoutDashboard } from 'lucide-react'
import { EmptyState } from '@/components/common/empty-state'
import { ErrorState } from '@/components/common/error-state'
import { Button } from '@/components/ui/button'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Textarea } from '@/components/ui/textarea'
import { ApiError } from '@/lib/api-client'
import { toast } from '@/lib/toast-store'
import { useDebounced } from '@/lib/use-debounced'
import { describeError } from '@/features/calculations/utils'
import { ConfirmDelete } from '@/features/calculations/confirm-delete'
import {
  useEvaluate,
  usePublishDashboard,
  useRefreshDashboard,
  type EvalWidgetInput,
} from '@/features/dashboards/api'
import { useAIAvailability } from '@/features/ai/api'
import { AIEditPanel } from '@/features/ai/edit-panel'
import { AddWidgetPanel } from '@/features/dashboards/builder/add-widget-panel'
import { emptyAggregation } from '@/features/dashboards/builder/config-utils'
import { DashboardCanvas } from '@/features/dashboards/builder/dashboard-canvas'
import type { DashboardAccess } from '@/features/sharing/types'
import { ShareDialog } from '@/features/sharing/share-dialog'
import { ExportDialog } from '@/features/exports/export-dialog'
import { DashboardToolbar, type EditorMode } from '@/features/dashboards/builder/dashboard-toolbar'
import { DraftPageTabs } from '@/features/dashboards/builder/draft-page-tabs'
import {
  bodyOf,
  draftFromDocument,
  newId,
  newWidget,
  type DraftWidget,
} from '@/features/dashboards/builder/editor-state'
import { FilterBar } from '@/features/dashboards/builder/filter-bar'
import { DashboardFilterPanel } from '@/features/dashboards/builder/filter-panel'
import * as I from '@/features/dashboards/builder/interaction'
import {
  useDashboardEditor,
  useUnsavedGuard,
} from '@/features/dashboards/builder/use-dashboard-editor'
import { WidgetConfigurationPanel } from '@/features/dashboards/builder/widget-configuration-panel'
import { WidgetContainer } from '@/features/dashboards/builder/widget-container'
import { DashboardWarnings } from '@/features/dashboards/dashboard-warnings'
import type {
  DashboardModel,
  DashboardWarning,
  TableQuery,
  ValidationIssue,
  Visualization,
  WidgetResult,
} from '@/features/dashboards/types'
import { VIZ_LABELS } from '@/features/dashboards/types'
import { WidgetDetailsPanel } from '@/features/dashboards/widget-details-panel'

const warningsOf = (results: WidgetResult[]): DashboardWarning[] =>
  results.flatMap((r) => {
    const out: DashboardWarning[] = []
    if (r.status === 'error' || r.status === 'unavailable') {
      out.push({
        widget_id: r.widget_id,
        widget_title: r.title,
        severity: 'error',
        code: r.status,
        message: r.message ?? 'This widget could not be calculated.',
      })
    }
    for (const w of r.warnings) {
      out.push({
        widget_id: r.widget_id,
        widget_title: r.title,
        severity: 'warning',
        code: w.code,
        message: w.message,
      })
    }
    return out
  })

export function DashboardEditor({
  dashboard,
  access,
  fetchLatest,
}: {
  dashboard: DashboardModel
  access: DashboardAccess
  fetchLatest: () => Promise<DashboardModel>
}) {
  const qc = useQueryClient()
  const ed = useDashboardEditor(dashboard)
  const { draft } = ed
  const [mode, setMode] = useState<EditorMode>('view')
  const [pageId, setPageId] = useState<string>(draft.pages[0]!.id)
  const [rawIt, setIt] = useState<I.Interaction>(I.emptyInteraction())
  const [tables, setTables] = useState<Record<string, TableQuery>>({})
  const [addOpen, setAddOpen] = useState(false)
  const [shareOpen, setShareOpen] = useState(false)
  const [config, setConfig] = useState<{ widget: DraftWidget; isNew: boolean } | null>(null)
  const [deleting, setDeleting] = useState<string | null>(null)
  const [details, setDetails] = useState<string | null>(null)
  const [filtersOpen, setFiltersOpen] = useState<'list' | 'new' | null>(null)
  const [settingsOpen, setSettingsOpen] = useState(false)
  const [issues, setIssues] = useState<ValidationIssue[] | null>(null)
  const [publishing, setPublishing] = useState(false)
  const [aiEditOpen, setAiEditOpen] = useState(false)
  const [exportOpen, setExportOpen] = useState(false)
  const aiStatus = useAIAvailability()
  const refresh = useRefreshDashboard(dashboard.id)
  const publish = usePublishDashboard(dashboard.id)
  const editing = mode === 'edit'
  const aiReady = Boolean(aiStatus.data?.available)
  useUnsavedGuard(ed.dirty)

  const page = draft.pages.find((p) => p.id === pageId) ?? draft.pages[0]!
  // Interaction state never outlives the widgets/filters it refers to (delete, undo).
  const it = useMemo(
    () =>
      I.prune(
        rawIt,
        new Set(draft.pages.flatMap((p) => p.widgets.map((w) => w.id))),
        new Set(draft.filters.map((f) => f.id)),
      ),
    [rawIt, draft],
  )

  // ---- evaluation: the draft configuration + interaction, calculated by the BI engine -------------
  const evalWidgets = useMemo<EvalWidgetInput[]>(
    () =>
      page.widgets.map((w) => {
        const q = tables[w.id]
        return {
          id: w.id,
          page_id: page.id,
          // title/description/layout do not change the numbers, so they stay out of the request.
          body: { ...bodyOf(w, false), title: 'Widget', description: '' },
          opts: q ? { table_page: q.page, table_sort: q.sort, table_sort_dir: q.dir } : null,
        }
      }),
    [page, tables],
  )
  const debounced = useDebounced(evalWidgets, 250)
  const selections = useMemo(() => I.buildSelections(draft.filters, it), [draft.filters, it])
  const drills = useMemo(() => I.buildDrills(it), [it])
  const evaluation = useEvaluate({
    projectId: dashboard.project_id,
    widgets: debounced,
    selections,
    drills,
    enabled: true,
  })
  // The request carries a placeholder title (titles do not change numbers, so they stay out of the
  // query key); everything shown to the person uses the draft's own titles.
  const results = useMemo(() => {
    const titles = new Map(draft.pages.flatMap((p) => p.widgets.map((w) => [w.id, w.title])))
    return new Map(
      (evaluation.data ?? []).map((r) => [
        r.widget_id,
        { ...r, title: titles.get(r.widget_id) ?? r.title },
      ]),
    )
  }, [evaluation.data, draft.pages])
  const warnings = useMemo(() => warningsOf([...results.values()]), [results])

  // ---- actions -------------------------------------------------------------------------------------
  const widgetOf = (id: string) => draft.pages.flatMap((p) => p.widgets).find((w) => w.id === id)
  const startAdd = (viz: Visualization) => {
    setAddOpen(false)
    setConfig({
      isNew: true,
      widget: newWidget(
        viz,
        VIZ_LABELS[viz],
        emptyAggregation(viz),
        null,
        page.widgets.map((w) => w.layout),
      ),
    })
  }
  const apply = (w: DraftWidget) => {
    if (config?.isNew) ed.dispatch({ type: 'addWidget', pageId: page.id, widget: w })
    else {
      const { id: _id, ...patch } = w
      void _id
      ed.dispatch({ type: 'updateWidget', id: w.id, patch })
    }
    setConfig(null)
  }
  const doSave = async () => {
    const ok = await ed.save()
    if (ok) toast.success('Dashboard saved.')
    return ok
  }
  const doPublish = async () => {
    setPublishing(true)
    try {
      if (ed.dirty && !(await doSave())) return
      await publish.mutateAsync(true)
      toast.success('Dashboard published.')
    } catch (e) {
      if (e instanceof ApiError && e.status === 422 && Array.isArray(e.details))
        setIssues(e.details as ValidationIssue[])
      else toast.error(describeError(e))
    } finally {
      setPublishing(false)
    }
  }
  const doUnpublish = async () => {
    try {
      await publish.mutateAsync(false)
      toast.success('Dashboard is a draft again.')
    } catch (e) {
      toast.error(describeError(e))
    }
  }
  const doRefresh = async () => {
    try {
      const r = await refresh.mutateAsync()
      await qc.invalidateQueries({ queryKey: ['dashboards', 'evaluate'] })
      if (r.refreshed_at) toast.success('Dashboard refreshed from the current data.')
      else toast.error('Refresh finished with problems; some widgets could not be calculated.')
    } catch (e) {
      toast.error(describeError(e))
    }
  }
  const reloadLatest = async () => {
    try {
      ed.reload(await fetchLatest())
      setIt(I.emptyInteraction())
    } catch (e) {
      toast.error(describeError(e))
    }
  }

  const renderWidget = (w: DraftWidget) => (
    <WidgetContainer
      widget={w}
      result={results.get(w.id)}
      loading={evaluation.isPending}
      editing={editing}
      selected={I.selectedValues(it, w.id)}
      tableQuery={tables[w.id]}
      onTableQuery={(id, q) => setTables((t) => ({ ...t, [id]: q }))}
      onSelectCategory={(id, field, fieldName, value) => {
        const src = widgetOf(id)
        if (!src?.source_worksheet_id) return
        setIt((c) =>
          I.toggleCross(
            c,
            {
              widgetId: id,
              pageId: page.id,
              worksheetId: src.source_worksheet_id!,
              fieldId: field,
              fieldName,
            },
            value,
          ),
        )
      }}
      onClearSelection={(id) => setIt((c) => I.clearCross(c, id))}
      onDrillDown={(id, v) => setIt((c) => I.drillInto(c, id, v))}
      onDrillUp={(id, level) => setIt((c) => I.drillUp(c, id, level))}
      onConfigure={(id) => {
        const target = widgetOf(id)
        if (target) setConfig({ widget: target, isNew: false })
      }}
      onDelete={setDeleting}
      onDetails={setDetails}
    />
  )

  const deletingWidget = deleting ? widgetOf(deleting) : undefined
  return (
    <div className="space-y-5">
      <DashboardToolbar
        name={draft.name}
        description={draft.description}
        projectId={dashboard.project_id}
        projectName={dashboard.project_name}
        status={dashboard.status}
        mode={mode}
        dirty={ed.dirty}
        saveStatus={ed.status}
        savedAt={ed.savedAt ?? dashboard.updated_at}
        canUndo={ed.canUndo}
        canRedo={ed.canRedo}
        refreshing={refresh.isPending}
        busy={publishing || ed.status === 'saving'}
        onMode={setMode}
        onUndo={() => ed.dispatch({ type: 'undo' })}
        onRedo={() => ed.dispatch({ type: 'redo' })}
        onRefresh={() => void doRefresh()}
        onSettings={() => setSettingsOpen(true)}
        onAddWidget={() => setAddOpen(true)}
        onAddFilter={() => setFiltersOpen('new')}
        aiEdit={{
          enabled: aiReady,
          reason: aiStatus.isPending
            ? 'Checking AI settings…'
            : 'AI is not set up on this server. An administrator can configure it in Settings.',
          onOpen: () => setAiEditOpen(true),
        }}
        role={access.role}
        canEdit={access.can_edit}
        canManage={access.can_manage}
        onShare={() => setShareOpen(true)}
        onExport={() => setExportOpen(true)}
        onSave={() => void doSave()}
        onPublish={() => void doPublish()}
        onUnpublish={() => void doUnpublish()}
      />
      {mode === 'preview' && (
        <p role="status" className="rounded-lg border bg-accent px-3 py-2 text-sm">
          Preview: this is how the dashboard looks to a viewer, including unsaved changes. Nothing
          is saved until you press Save.
        </p>
      )}
      {editing && dashboard.status === 'published' && (
        <p
          role="status"
          className="rounded-lg border border-warning/40 bg-warning/10 px-3 py-2 text-sm"
        >
          This dashboard is published. Saved changes take effect immediately.
        </p>
      )}
      {ed.status === 'conflict' && (
        <div
          role="alert"
          className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-destructive/30 bg-destructive/5 p-3 text-sm"
        >
          <span>
            {ed.error ?? 'This dashboard was changed elsewhere.'} Your edits were not saved.
          </span>
          <Button size="sm" variant="outline" onClick={() => void reloadLatest()}>
            Load latest and discard my changes
          </Button>
        </div>
      )}
      {ed.status === 'error' && (
        <div
          role="alert"
          className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-destructive/30 bg-destructive/5 p-3 text-sm"
        >
          <span>{ed.error ?? 'Saving failed.'} Your changes are still here.</span>
          <Button size="sm" variant="outline" onClick={() => void doSave()}>
            Try again
          </Button>
        </div>
      )}
      <FilterBar
        defs={draft.filters}
        widgets={page.widgets}
        pageId={page.id}
        interaction={it}
        onChange={(id, v) => setIt((c) => I.setFilterValue(c, id, v))}
        onClear={(id) => setIt((c) => I.clearFilter(c, id))}
        onResetFilters={() => setIt((c) => I.resetFilters(c))}
        onClearCrossValue={(id, v) => setIt((c) => I.clearCrossValue(c, id, v))}
        onClearCross={() => setIt((c) => I.clearAllCross(c))}
        onResetAll={() => setIt(I.resetAll())}
      />
      {editing && draft.filters.length > 0 && (
        <Button variant="ghost" size="sm" onClick={() => setFiltersOpen('list')}>
          Manage filters
        </Button>
      )}
      {evaluation.isError ? (
        <ErrorState
          title="Could not calculate the dashboard"
          message={describeError(evaluation.error)}
          onRetry={() => void evaluation.refetch()}
        />
      ) : (
        <DashboardWarnings warnings={warnings} />
      )}
      <DraftPageTabs
        pages={draft.pages}
        activeId={page.id}
        editing={editing}
        onChange={setPageId}
        onAdd={(name) => {
          const id = newId()
          ed.dispatch({ type: 'addPage', page: { id, name, description: '', widgets: [] } })
          setPageId(id)
        }}
        onRename={(id, name) => ed.dispatch({ type: 'renamePage', id, name })}
        onMove={(id, delta) => ed.dispatch({ type: 'movePage', id, delta })}
        onRemove={(id) => ed.dispatch({ type: 'removePage', id })}
      />
      <div role="tabpanel" id={`panel-${page.id}`} aria-labelledby={`tab-${page.id}`}>
        {page.widgets.length === 0 ? (
          <EmptyState
            icon={LayoutDashboard}
            title="This page is empty"
            description={
              editing
                ? 'Use “Add widget” to place a KPI, chart or table on this page.'
                : 'No widgets on this page. Switch to Edit to add some.'
            }
          />
        ) : (
          <DashboardCanvas
            widgets={page.widgets}
            editing={editing}
            renderWidget={renderWidget}
            onLayoutCommit={(items) => ed.dispatch({ type: 'setLayouts', pageId: page.id, items })}
          />
        )}
      </div>

      {addOpen && <AddWidgetPanel onChoose={startAdd} onClose={() => setAddOpen(false)} />}
      {config && (
        <WidgetConfigurationPanel
          key={config.widget.id}
          projectId={dashboard.project_id}
          initial={config.widget}
          isNew={config.isNew}
          otherLayouts={page.widgets.filter((w) => w.id !== config.widget.id).map((w) => w.layout)}
          onApply={apply}
          onCancel={() => setConfig(null)}
        />
      )}
      {filtersOpen && (
        <DashboardFilterPanel
          projectId={dashboard.project_id}
          filters={draft.filters}
          pages={draft.pages}
          activePageId={page.id}
          startNew={filtersOpen === 'new'}
          onAdd={(filter) => ed.dispatch({ type: 'addFilter', filter })}
          onUpdate={(filter) => ed.dispatch({ type: 'updateFilter', filter })}
          onRemove={(id) => ed.dispatch({ type: 'removeFilter', id })}
          onClose={() => setFiltersOpen(null)}
        />
      )}
      <ConfirmDelete
        title={`Delete widget “${deletingWidget?.title ?? ''}”?`}
        description="Only this widget is removed from the dashboard (once you save). KPI definitions, worksheets and source data are never deleted. You can undo until you save."
        open={deleting !== null}
        pending={false}
        error={null}
        onOpenChange={(o) => !o && setDeleting(null)}
        onConfirm={() => {
          if (deleting) ed.dispatch({ type: 'removeWidget', id: deleting })
          setDeleting(null)
        }}
      />
      <WidgetDetailsPanel
        result={details ? (results.get(details) ?? null) : null}
        onClose={() => setDetails(null)}
      />
      {shareOpen && access.can_manage && (
        <ShareDialog
          dashboardId={dashboard.id}
          dashboardName={dashboard.name}
          onClose={() => setShareOpen(false)}
        />
      )}
      {exportOpen && (
        <ExportDialog
          dashboard={dashboard}
          activePageId={page.id}
          dirty={ed.dirty}
          onClose={() => setExportOpen(false)}
        />
      )}
      {aiEditOpen && (
        <AIEditPanel
          dashboardId={dashboard.id}
          dirty={ed.dirty}
          getDocument={ed.getDocument}
          onClose={() => setAiEditOpen(false)}
          onAccept={(doc) => {
            // One history step: Undo restores the previous draft. Nothing is saved here.
            ed.dispatch({ type: 'replaceDraft', draft: draftFromDocument(doc) })
            setAiEditOpen(false)
            setMode('edit')
            toast.success('AI changes loaded into your draft. Review them, then press Save.')
          }}
        />
      )}
      {settingsOpen && (
        <SettingsDialog
          name={draft.name}
          description={draft.description}
          onClose={() => setSettingsOpen(false)}
          onApply={(name, description) => {
            ed.dispatch({ type: 'setDetails', name, description })
            setSettingsOpen(false)
            setMode((m) => (m === 'view' ? 'edit' : m))
          }}
        />
      )}
      {issues && (
        <IssuesDialog
          issues={issues}
          draft={draft.pages.flatMap((p) => p.widgets)}
          onClose={() => setIssues(null)}
        />
      )}
    </div>
  )
}

function SettingsDialog({
  name: n0,
  description: d0,
  onApply,
  onClose,
}: {
  name: string
  description: string
  onApply: (name: string, description: string) => void
  onClose: () => void
}) {
  const [name, setName] = useState(n0)
  const [description, setDescription] = useState(d0)
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Dashboard settings</DialogTitle>
          <DialogDescription>
            Changes apply to the draft; press Save to store them.
          </DialogDescription>
        </DialogHeader>
        <form
          className="space-y-3"
          onSubmit={(e) => {
            e.preventDefault()
            if (name.trim()) onApply(name.trim(), description.trim())
          }}
        >
          <div className="space-y-1.5">
            <Label htmlFor="dash-name">Name</Label>
            <Input
              id="dash-name"
              value={name}
              maxLength={160}
              onChange={(e) => setName(e.target.value)}
            />
          </div>
          <div className="space-y-1.5">
            <Label htmlFor="dash-desc">Description</Label>
            <Textarea
              id="dash-desc"
              value={description}
              maxLength={1000}
              onChange={(e) => setDescription(e.target.value)}
            />
          </div>
          <DialogFooter>
            <Button type="button" variant="ghost" onClick={onClose}>
              Cancel
            </Button>
            <Button type="submit" disabled={!name.trim()}>
              Apply
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  )
}

function IssuesDialog({
  issues,
  draft,
  onClose,
}: {
  issues: ValidationIssue[]
  draft: DraftWidget[]
  onClose: () => void
}) {
  const title = (id: string | null) => draft.find((w) => w.id === id)?.title
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>This dashboard cannot be published yet</DialogTitle>
          <DialogDescription>Fix these problems, save, and publish again.</DialogDescription>
        </DialogHeader>
        <ul className="list-disc space-y-1 pl-5 text-sm" data-testid="publish-issues">
          {issues.map((i, k) => (
            <li key={k}>
              {title(i.widget_id) && <b>{title(i.widget_id)}: </b>}
              {i.message}
            </li>
          ))}
        </ul>
        <DialogFooter>
          <Button onClick={onClose}>Close</Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}
