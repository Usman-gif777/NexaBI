import { useState } from 'react'
import { Pencil, Plus, Trash2 } from 'lucide-react'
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
import { Select } from '@/components/ui/select'
import { useFieldCatalog } from '@/features/calculations/api'
import type { DraftPage } from '@/features/dashboards/builder/editor-state'
import { newId } from '@/features/dashboards/builder/editor-state'
import {
  FILTER_TYPE_LABELS,
  filterTypesFor,
  rangeProblem,
  summarize,
} from '@/features/dashboards/builder/filter-utils'
import { WorksheetPicker } from '@/features/dashboards/builder/worksheet-picker'
import type {
  FilterDefinition,
  FilterScope,
  FilterType,
  FilterValue,
} from '@/features/dashboards/types'

/** Add, edit and delete the dashboard's saved filter definitions (applied to the draft; saved with the dashboard). */
export function DashboardFilterPanel({
  projectId,
  filters,
  pages,
  activePageId,
  onAdd,
  onUpdate,
  onRemove,
  onClose,
  startNew,
}: {
  projectId: string
  filters: FilterDefinition[]
  pages: DraftPage[]
  activePageId: string
  onAdd: (f: FilterDefinition) => void
  onUpdate: (f: FilterDefinition) => void
  onRemove: (id: string) => void
  onClose: () => void
  startNew: boolean
}) {
  const [editing, setEditing] = useState<FilterDefinition | 'new' | null>(startNew ? 'new' : null)
  const [pendingDelete, setPendingDelete] = useState<string | null>(null)
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="max-h-dvh max-w-xl overflow-y-auto">
        <DialogHeader>
          <DialogTitle>Dashboard filters</DialogTitle>
          <DialogDescription>
            Filters narrow the widgets that read the same worksheet. Options are loaded from the
            real data, a bounded list at a time.
          </DialogDescription>
        </DialogHeader>
        {editing ? (
          <FilterForm
            key={editing === 'new' ? 'new' : editing.id}
            projectId={projectId}
            initial={editing === 'new' ? null : editing}
            pages={pages}
            activePageId={activePageId}
            onCancel={() => setEditing(null)}
            onSave={(f) => {
              if (editing === 'new') onAdd(f)
              else onUpdate(f)
              setEditing(null)
            }}
          />
        ) : (
          <>
            {filters.length === 0 ? (
              <p className="text-sm text-muted-foreground">This dashboard has no filters yet.</p>
            ) : (
              <ul className="space-y-2" aria-label="Filters">
                {filters.map((f) => (
                  <li
                    key={f.id}
                    className="flex items-center justify-between gap-2 rounded-lg border p-2 text-sm"
                  >
                    <span className="min-w-0">
                      <b>{f.title}</b>
                      <span className="block truncate text-xs text-muted-foreground">
                        {FILTER_TYPE_LABELS[f.filter_type]} · {f.scope}
                        {f.default_value
                          ? ` · default: ${summarize(f.filter_type, f.default_value)}`
                          : ''}
                        {f.worksheet_id === null ? ' · worksheet missing' : ''}
                      </span>
                    </span>
                    <span className="flex shrink-0 gap-1">
                      <Button
                        variant="ghost"
                        size="icon"
                        aria-label={`Edit ${f.title} filter`}
                        onClick={() => setEditing(f)}
                      >
                        <Pencil className="size-4" />
                      </Button>
                      {pendingDelete === f.id ? (
                        <>
                          <Button
                            size="sm"
                            variant="destructive"
                            onClick={() => {
                              onRemove(f.id)
                              setPendingDelete(null)
                            }}
                          >
                            Confirm delete
                          </Button>
                          <Button size="sm" variant="ghost" onClick={() => setPendingDelete(null)}>
                            Keep
                          </Button>
                        </>
                      ) : (
                        <Button
                          variant="ghost"
                          size="icon"
                          aria-label={`Delete ${f.title} filter`}
                          onClick={() => setPendingDelete(f.id)}
                        >
                          <Trash2 className="size-4" />
                        </Button>
                      )}
                    </span>
                  </li>
                ))}
              </ul>
            )}
            <DialogFooter>
              <Button type="button" onClick={() => setEditing('new')}>
                <Plus className="size-4" /> New filter
              </Button>
            </DialogFooter>
          </>
        )}
      </DialogContent>
    </Dialog>
  )
}

function FilterForm({
  projectId,
  initial,
  pages,
  activePageId,
  onCancel,
  onSave,
}: {
  projectId: string
  initial: FilterDefinition | null
  pages: DraftPage[]
  activePageId: string
  onCancel: () => void
  onSave: (f: FilterDefinition) => void
}) {
  const [title, setTitle] = useState(initial?.title ?? '')
  const [worksheetId, setWorksheetId] = useState<string | null>(initial?.worksheet_id ?? null)
  const [columnId, setColumnId] = useState(initial?.column_id ?? '')
  const [type, setType] = useState<FilterType | ''>(initial?.filter_type ?? '')
  const [scope, setScope] = useState<FilterScope>(initial?.scope ?? 'dashboard')
  const [pageId, setPageId] = useState(initial?.page_id ?? activePageId)
  const [widgetId, setWidgetId] = useState(initial?.widget_id ?? '')
  const [def, setDef] = useState<FilterValue>(initial?.default_value ?? {})
  const catalog = useFieldCatalog(worksheetId ?? '')
  const fields = (catalog.data?.fields ?? []).filter(
    (f) => f.usable && filterTypesFor(f.data_type).length > 0,
  )
  const field = fields.find((f) => f.id === columnId)
  const types = field ? filterTypesFor(field.data_type) : []
  const widgets = pages.flatMap((p) =>
    p.widgets.map((w) => ({ id: w.id, title: w.title, page: p.name })),
  )
  const problem = type ? rangeProblem(type, def) : null
  const valid =
    title.trim() &&
    worksheetId &&
    columnId &&
    type &&
    !problem &&
    (scope !== 'widget' || widgetId) &&
    (scope !== 'page' || pageId)
  return (
    <form
      className="space-y-3"
      onSubmit={(e) => {
        e.preventDefault()
        if (!valid || !type || !worksheetId) return
        const empty = Object.values(def).every(
          (v) => v === null || v === undefined || (Array.isArray(v) && v.length === 0) || v === '',
        )
        onSave({
          id: initial?.id ?? newId(),
          title: title.trim(),
          scope,
          page_id: scope === 'page' ? pageId : null,
          widget_id: scope === 'widget' ? widgetId : null,
          worksheet_id: worksheetId,
          column_id: columnId,
          filter_type: type,
          default_value: empty ? null : def,
        })
      }}
    >
      <div className="space-y-1.5">
        <Label htmlFor="f-title">Title</Label>
        <Input
          id="f-title"
          value={title}
          maxLength={120}
          onChange={(e) => setTitle(e.target.value)}
        />
      </div>
      <WorksheetPicker
        idPrefix="flt"
        projectId={projectId}
        value={worksheetId}
        onChange={(id) => {
          setWorksheetId(id)
          setColumnId('')
          setType('')
        }}
      />
      <div className="grid gap-3 sm:grid-cols-2">
        <div className="space-y-1.5">
          <Label htmlFor="f-column">Target column</Label>
          <Select
            id="f-column"
            value={columnId}
            disabled={!worksheetId}
            onChange={(e) => {
              setColumnId(e.target.value)
              const f = fields.find((x) => x.id === e.target.value)
              const t = f ? filterTypesFor(f.data_type) : []
              setType(t[0] ?? '')
              setDef({})
              if (f && !title.trim()) setTitle(f.name)
            }}
          >
            <option value="">Select a column…</option>
            {fields.map((f) => (
              <option key={f.id} value={f.id}>
                {f.name} ({f.data_type})
              </option>
            ))}
          </Select>
        </div>
        <div className="space-y-1.5">
          <Label htmlFor="f-type">Filter type</Label>
          <Select
            id="f-type"
            value={type}
            disabled={!field}
            onChange={(e) => {
              setType(e.target.value as FilterType)
              setDef({})
            }}
          >
            {types.map((t) => (
              <option key={t} value={t}>
                {FILTER_TYPE_LABELS[t]}
              </option>
            ))}
          </Select>
          {field && (
            <p className="text-xs text-muted-foreground">
              Only types that fit a {field.data_type} column are offered.
            </p>
          )}
        </div>
      </div>
      <div className="grid gap-3 sm:grid-cols-2">
        <div className="space-y-1.5">
          <Label htmlFor="f-scope">Applies to</Label>
          <Select
            id="f-scope"
            value={scope}
            onChange={(e) => setScope(e.target.value as FilterScope)}
          >
            <option value="dashboard">Whole dashboard</option>
            <option value="page">One page</option>
            <option value="widget">One widget</option>
          </Select>
        </div>
        {scope === 'page' && (
          <div className="space-y-1.5">
            <Label htmlFor="f-page">Page</Label>
            <Select id="f-page" value={pageId} onChange={(e) => setPageId(e.target.value)}>
              {pages.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.name}
                </option>
              ))}
            </Select>
          </div>
        )}
        {scope === 'widget' && (
          <div className="space-y-1.5">
            <Label htmlFor="f-widget">Widget</Label>
            <Select id="f-widget" value={widgetId} onChange={(e) => setWidgetId(e.target.value)}>
              <option value="">Select a widget…</option>
              {widgets.map((w) => (
                <option key={w.id} value={w.id}>
                  {w.title} ({w.page})
                </option>
              ))}
            </Select>
          </div>
        )}
      </div>
      {type && (type === 'text' || type === 'numeric_range' || type === 'date_range') && (
        <fieldset className="space-y-1.5">
          <legend className="text-sm font-medium">Default value (optional)</legend>
          {type === 'text' && (
            <Input
              aria-label="Default text"
              value={def.text ?? ''}
              onChange={(e) => setDef({ text: e.target.value || null })}
            />
          )}
          {type === 'numeric_range' && (
            <div className="flex items-center gap-2">
              <Input
                aria-label="Default minimum"
                type="number"
                value={def.min ?? ''}
                onChange={(e) => setDef({ ...def, min: e.target.value || null })}
              />
              <span aria-hidden="true">–</span>
              <Input
                aria-label="Default maximum"
                type="number"
                value={def.max ?? ''}
                onChange={(e) => setDef({ ...def, max: e.target.value || null })}
              />
            </div>
          )}
          {type === 'date_range' && (
            <div className="flex items-center gap-2">
              <Input
                aria-label="Default start date"
                type="date"
                value={def.start ?? ''}
                onChange={(e) => setDef({ ...def, start: e.target.value || null })}
              />
              <span aria-hidden="true">–</span>
              <Input
                aria-label="Default end date"
                type="date"
                value={def.end ?? ''}
                onChange={(e) => setDef({ ...def, end: e.target.value || null })}
              />
            </div>
          )}
          {problem && (
            <p role="alert" className="text-xs text-destructive">
              {problem}
            </p>
          )}
        </fieldset>
      )}
      {(type === 'select' || type === 'multi_select') && (
        <p className="text-xs text-muted-foreground">
          Choose default categories from the filter bar after adding it, then save the dashboard.
        </p>
      )}
      <DialogFooter>
        <Button type="button" variant="ghost" onClick={onCancel}>
          Cancel
        </Button>
        <Button type="submit" disabled={!valid}>
          {initial ? 'Update filter' : 'Add filter'}
        </Button>
      </DialogFooter>
    </form>
  )
}
