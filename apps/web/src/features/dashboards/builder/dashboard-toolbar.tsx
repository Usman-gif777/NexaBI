import {
  Download,
  Share2,
  Eye,
  Filter,
  Pencil,
  Plus,
  RefreshCw,
  Redo2,
  Save,
  Settings,
  Sparkles,
  Undo2,
  Upload,
  EyeOff,
  Loader2,
} from 'lucide-react'
import { Link } from 'react-router-dom'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { SaveStatusIndicator } from '@/features/dashboards/builder/save-status'
import type { SaveStatus } from '@/features/dashboards/builder/use-dashboard-editor'
import type { DashboardStatus } from '@/features/dashboards/types'

export type EditorMode = 'view' | 'edit' | 'preview'

export interface ToolbarProps {
  name: string
  description: string
  projectId: string
  projectName: string
  status: DashboardStatus
  mode: EditorMode
  dirty: boolean
  saveStatus: SaveStatus
  savedAt: string | null
  canUndo: boolean
  canRedo: boolean
  refreshing: boolean
  busy: boolean
  onMode: (m: EditorMode) => void
  onUndo: () => void
  onRedo: () => void
  onRefresh: () => void
  onSettings: () => void
  onAddWidget: () => void
  onAddFilter: () => void
  /** Absent when the AI is not set up; the button is then disabled with the reason. */
  aiEdit?: { enabled: boolean; reason?: string; onOpen: () => void }
  onExport?: () => void
  /** The caller's role on this dashboard; viewers get no editing, refresh, publish or share controls. */
  role: 'owner' | 'editor' | 'viewer'
  canEdit: boolean
  canManage: boolean
  onShare?: () => void
  onSave: () => void
  onPublish: () => void
  onUnpublish: () => void
}

/** Header (identity, status, mode) and the action row. Only actions that really exist are shown. */
export function DashboardToolbar(p: ToolbarProps) {
  const editing = p.mode === 'edit'
  return (
    <header className="space-y-3">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-2">
            <h1 className="truncate text-2xl font-semibold tracking-tight">{p.name}</h1>
            <Badge
              variant={p.status === 'published' ? 'default' : 'secondary'}
              data-testid="status-badge"
            >
              {p.status === 'published' ? 'Published' : 'Draft'}
            </Badge>
            {p.role !== 'owner' && (
              <Badge variant="outline" data-testid="role-badge">
                Shared with you · {p.role === 'editor' ? 'Editor' : 'Viewer'}
              </Badge>
            )}
          </div>
          <p className="text-sm text-muted-foreground">
            Project{' '}
            <Link className="underline-offset-2 hover:underline" to={`/projects/${p.projectId}`}>
              {p.projectName}
            </Link>
            {p.description && (
              <span>
                {' '}
                · <span>{p.description}</span>
              </span>
            )}
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <SaveStatusIndicator dirty={p.dirty} status={p.saveStatus} savedAt={p.savedAt} />
          <Button
            variant="ghost"
            size="icon"
            aria-label="Undo"
            disabled={!editing || !p.canUndo}
            onClick={p.onUndo}
          >
            <Undo2 className="size-4" />
          </Button>
          <Button
            variant="ghost"
            size="icon"
            aria-label="Redo"
            disabled={!editing || !p.canRedo}
            onClick={p.onRedo}
          >
            <Redo2 className="size-4" />
          </Button>
          {p.canEdit && (
            <Button
              variant="outline"
              size="sm"
              onClick={p.onRefresh}
              disabled={p.refreshing || p.dirty}
              title={p.dirty ? 'Save first: refresh recalculates the saved dashboard' : undefined}
            >
              {p.refreshing ? (
                <Loader2 className="size-4 animate-spin" />
              ) : (
                <RefreshCw className="size-4" />
              )}{' '}
              Refresh
            </Button>
          )}
          {p.canManage && (
            <Button
              variant="outline"
              size="icon"
              aria-label="Dashboard settings"
              onClick={p.onSettings}
            >
              <Settings className="size-4" />
            </Button>
          )}
        </div>
      </div>
      <div
        className="flex flex-wrap items-center gap-2"
        role="toolbar"
        aria-label="Dashboard actions"
      >
        {p.onExport && p.mode !== 'preview' && (
          <Button size="sm" variant="outline" onClick={p.onExport}>
            <Download className="size-4" /> Export
          </Button>
        )}
        {p.canManage && p.onShare && p.mode !== 'preview' && (
          <Button size="sm" variant="outline" onClick={p.onShare}>
            <Share2 className="size-4" /> Share
          </Button>
        )}
        {p.mode === 'view' && p.canEdit && (
          <Button size="sm" onClick={() => p.onMode('edit')}>
            <Pencil className="size-4" /> Edit
          </Button>
        )}
        {editing && (
          <>
            <Button size="sm" onClick={p.onAddWidget}>
              <Plus className="size-4" /> Add widget
            </Button>
            <Button size="sm" variant="outline" onClick={p.onAddFilter}>
              <Filter className="size-4" /> Add filter
            </Button>
            {p.aiEdit && (
              <Button
                size="sm"
                variant="outline"
                disabled={!p.aiEdit.enabled}
                title={p.aiEdit.enabled ? undefined : p.aiEdit.reason}
                onClick={p.aiEdit.onOpen}
              >
                <Sparkles className="size-4" /> Edit with AI
              </Button>
            )}
            <Button size="sm" onClick={p.onSave} disabled={!p.dirty || p.saveStatus === 'saving'}>
              {p.saveStatus === 'saving' ? (
                <Loader2 className="size-4 animate-spin" />
              ) : (
                <Save className="size-4" />
              )}{' '}
              Save
            </Button>
            <Button size="sm" variant="outline" onClick={() => p.onMode('preview')}>
              <Eye className="size-4" /> Preview
            </Button>
            <Button size="sm" variant="outline" onClick={() => p.onMode('view')}>
              Done editing
            </Button>
          </>
        )}
        {p.mode === 'preview' && (
          <Button size="sm" variant="outline" onClick={() => p.onMode('edit')}>
            <EyeOff className="size-4" /> Back to editing
          </Button>
        )}
        {p.canManage && p.mode !== 'view' && p.status === 'draft' && (
          <Button
            size="sm"
            variant="secondary"
            onClick={p.onPublish}
            disabled={p.busy}
            title={p.dirty ? 'Unsaved changes are saved first' : undefined}
          >
            <Upload className="size-4" /> Publish
          </Button>
        )}
        {p.canManage && p.mode !== 'view' && p.status === 'published' && (
          <>
            <Button size="sm" variant="secondary" onClick={p.onPublish} disabled={p.busy}>
              <Upload className="size-4" /> Publish changes
            </Button>
            <Button size="sm" variant="ghost" onClick={p.onUnpublish} disabled={p.busy}>
              Unpublish
            </Button>
          </>
        )}
      </div>
    </header>
  )
}
