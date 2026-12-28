import { useState } from 'react'
import { Link } from 'react-router-dom'
import { BarChart3, ChevronLeft, ChevronRight, Plus, Search, Trash2 } from 'lucide-react'
import { EmptyState } from '@/components/common/empty-state'
import { ErrorState } from '@/components/common/error-state'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card } from '@/components/ui/card'
import { Input } from '@/components/ui/input'
import { Select } from '@/components/ui/select'
import { Skeleton } from '@/components/ui/skeleton'
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@/components/ui/table'
import { ConfirmDelete } from '@/features/calculations/confirm-delete'
import { describeError } from '@/features/calculations/utils'
import { useDashboards, useDeleteDashboard } from '@/features/dashboards/api'
import type { DashboardStatus, DashboardSummary } from '@/features/dashboards/types'
import { useProjects } from '@/features/projects/api'
import { toast } from '@/lib/toast-store'
import { formatDate } from '@/lib/utils'

const PAGE_SIZE = 12

export function DashboardGallery({ fixedProjectId }: { fixedProjectId?: string }) {
  const [query, setQuery] = useState('')
  const [status, setStatus] = useState<DashboardStatus | ''>('')
  const [project, setProject] = useState('')
  const [page, setPage] = useState(1)
  const [target, setTarget] = useState<DashboardSummary | null>(null)
  const [delError, setDelError] = useState<string | null>(null)
  const projects = useProjects()
  const del = useDeleteDashboard()
  const projectId = fixedProjectId ?? project
  const q = useDashboards({
    q: query.trim(),
    status,
    project_id: projectId || undefined,
    page,
    page_size: PAGE_SIZE,
  })
  const pages = q.data ? Math.max(1, Math.ceil(q.data.total / q.data.page_size)) : 1
  const filtered = Boolean(query.trim() || status || project)

  return (
    <div className="space-y-4">
      <div className="flex flex-col gap-3 sm:flex-row">
        <div className="relative max-w-sm flex-1">
          <Search className="absolute top-2.5 left-3 size-4 text-muted-foreground" />
          <Input
            value={query}
            onChange={(e) => {
              setQuery(e.target.value)
              setPage(1)
            }}
            placeholder="Search dashboards…"
            aria-label="Search dashboards"
            className="pl-9"
          />
        </div>
        <div className="sm:w-40">
          <Select
            value={status}
            onChange={(e) => {
              setStatus(e.target.value as DashboardStatus | '')
              setPage(1)
            }}
            aria-label="Filter by status"
          >
            <option value="">All statuses</option>
            <option value="draft">Draft</option>
            <option value="published">Published</option>
          </Select>
        </div>
        {!fixedProjectId && (
          <div className="sm:w-52">
            <Select
              value={project}
              onChange={(e) => {
                setProject(e.target.value)
                setPage(1)
              }}
              aria-label="Filter by project"
            >
              <option value="">All projects</option>
              {(projects.data ?? []).map((p) => (
                <option key={p.id} value={p.id}>
                  {p.name}
                </option>
              ))}
            </Select>
          </div>
        )}
      </div>

      {q.isPending ? (
        <Skeleton className="h-48" aria-label="Loading dashboards" />
      ) : q.isError ? (
        <ErrorState
          title="Could not load dashboards"
          message={describeError(q.error)}
          onRetry={() => void q.refetch()}
        />
      ) : q.data.items.length === 0 ? (
        <EmptyState
          icon={BarChart3}
          title={filtered ? 'No dashboards match' : 'No dashboards yet'}
          description={
            filtered
              ? 'Try a different search or clear the filters.'
              : 'Create a dashboard from a processed worksheet. KPIs and charts are calculated from your data.'
          }
          action={
            !filtered && (
              <Button asChild>
                <Link
                  to={
                    fixedProjectId
                      ? `/projects/${fixedProjectId}/dashboards/new`
                      : '/dashboards/new'
                  }
                >
                  <Plus className="size-4" /> Create dashboard
                </Link>
              </Button>
            )
          }
        />
      ) : (
        <Card>
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Name</TableHead>
                <TableHead>Project</TableHead>
                <TableHead>Status</TableHead>
                <TableHead className="text-right">Pages</TableHead>
                <TableHead className="text-right">Widgets</TableHead>
                <TableHead>Updated</TableHead>
                <TableHead className="w-12" />
              </TableRow>
            </TableHeader>
            <TableBody>
              {q.data.items.map((d) => (
                <TableRow key={d.id}>
                  <TableCell className="font-medium">
                    <Link className="hover:underline" to={`/dashboards/${d.id}`}>
                      {d.name}
                    </Link>
                    {d.description && (
                      <p className="max-w-xs truncate text-xs font-normal text-muted-foreground">
                        {d.description}
                      </p>
                    )}
                  </TableCell>
                  <TableCell>{d.project_name}</TableCell>
                  <TableCell>
                    <Badge variant={d.status === 'published' ? 'success' : 'secondary'}>
                      {d.status}
                    </Badge>
                    {d.my_role && d.my_role !== 'owner' && (
                      <Badge variant="outline" className="ml-1">
                        Shared · {d.my_role}
                      </Badge>
                    )}
                  </TableCell>
                  <TableCell className="text-right tabular-nums">{d.page_count}</TableCell>
                  <TableCell className="text-right tabular-nums">{d.widget_count}</TableCell>
                  <TableCell>{formatDate(d.updated_at)}</TableCell>
                  <TableCell>
                    <Button
                      variant="ghost"
                      size="icon"
                      aria-label={`Delete ${d.name}`}
                      onClick={() => {
                        setDelError(null)
                        setTarget(d)
                      }}
                    >
                      <Trash2 className="size-4" />
                    </Button>
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
          <div className="flex items-center justify-between border-t px-4 py-2 text-xs text-muted-foreground">
            <span>
              {q.data.total} {q.data.total === 1 ? 'dashboard' : 'dashboards'}
            </span>
            <div className="flex items-center gap-1">
              <Button
                variant="ghost"
                size="icon"
                aria-label="Previous page"
                disabled={page <= 1}
                onClick={() => setPage(page - 1)}
              >
                <ChevronLeft className="size-4" />
              </Button>
              <span>
                Page {page} of {pages}
              </span>
              <Button
                variant="ghost"
                size="icon"
                aria-label="Next page"
                disabled={page >= pages}
                onClick={() => setPage(page + 1)}
              >
                <ChevronRight className="size-4" />
              </Button>
            </div>
          </div>
        </Card>
      )}

      <ConfirmDelete
        title={`Delete “${target?.name ?? ''}”?`}
        description="This removes the dashboard, its pages and widgets. Your project, data sources, worksheets, KPIs and measures are not deleted."
        open={target !== null}
        pending={del.isPending}
        error={delError}
        onOpenChange={(o) => !o && setTarget(null)}
        onConfirm={async () => {
          if (!target) return
          try {
            await del.mutateAsync(target.id)
            toast.success(`Deleted “${target.name}”.`)
            setTarget(null)
          } catch (e) {
            setDelError(describeError(e))
          }
        }}
      />
    </div>
  )
}
