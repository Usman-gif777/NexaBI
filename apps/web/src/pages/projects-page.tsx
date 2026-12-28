import { useMemo, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { FolderKanban, LayoutGrid, List, Plus, Search } from 'lucide-react'
import { EmptyState } from '@/components/common/empty-state'
import { ErrorState } from '@/components/common/error-state'
import { PageHeader } from '@/components/common/page-header'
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
import { useProjects } from '@/features/projects/api'
import { DeleteProjectDialog } from '@/features/projects/delete-project-dialog'
import { ProjectFormDialog } from '@/features/projects/project-form-dialog'
import { ProjectStatusBadge } from '@/features/projects/status-badge'
import type { Project, ProjectStatus } from '@/features/projects/types'
import { ProjectActionsMenu } from '@/features/projects/project-actions-menu'
import { ProjectCard } from '@/features/projects/project-card'
import {
  filterProjects,
  PROJECT_SORTS,
  type ProjectSort,
  sortProjects,
} from '@/features/projects/utils'
import { toast } from '@/lib/toast-store'
import { useUiStore } from '@/lib/ui-store'
import { formatDate } from '@/lib/utils'

export function ProjectsPage() {
  const { data, isPending, isError, error, refetch } = useProjects()
  const [searchParams, setSearchParams] = useSearchParams()
  const [query, setQuery] = useState('')
  const [status, setStatus] = useState<ProjectStatus | 'all'>('all')
  const [sort, setSort] = useState<ProjectSort>('updated_desc')
  const view = useUiStore((s) => s.projectsView)
  const setView = useUiStore((s) => s.setProjectsView)
  const [editing, setEditing] = useState<Project | undefined>()
  const [deleting, setDeleting] = useState<Project | null>(null)
  const [createOpen, setCreateOpen] = useState(searchParams.get('new') === '1')

  const closeCreate = (open: boolean) => {
    setCreateOpen(open)
    if (!open && searchParams.has('new')) setSearchParams({}, { replace: true })
  }

  const visible = useMemo(
    () => sortProjects(filterProjects(data ?? [], query, status), sort),
    [data, query, status, sort],
  )

  return (
    <>
      <PageHeader
        title="My Projects"
        description="Each project is a business analysis workspace for your data sources and, later, dashboards."
        actions={
          <Button onClick={() => setCreateOpen(true)}>
            <Plus /> New project
          </Button>
        }
      />

      {isPending && (
        <Card className="space-y-3 p-5" aria-busy="true" aria-label="Loading projects">
          <Skeleton className="h-9 w-full" />
          <Skeleton className="h-12 w-full" />
          <Skeleton className="h-12 w-full" />
        </Card>
      )}

      {isError && <ErrorState message={error.message} onRetry={() => void refetch()} />}

      {data && data.length === 0 && (
        <EmptyState
          icon={FolderKanban}
          title="No projects yet"
          description="Create your first project to start organising your work. Projects are saved to your local database."
          action={
            <Button onClick={() => setCreateOpen(true)}>
              <Plus /> Create project
            </Button>
          }
        />
      )}

      {data && data.length > 0 && (
        <div className="space-y-4">
          <div className="flex flex-col gap-3 sm:flex-row">
            <div className="relative max-w-sm flex-1">
              <Search className="absolute top-2.5 left-3 size-4 text-muted-foreground" />
              <Input
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder="Search projects…"
                aria-label="Search projects"
                className="pl-9"
              />
            </div>
            <div className="sm:w-44">
              <Select
                value={status}
                onChange={(e) => setStatus(e.target.value as ProjectStatus | 'all')}
                aria-label="Filter by status"
              >
                <option value="all">All statuses</option>
                <option value="active">Active</option>
                <option value="archived">Archived</option>
              </Select>
            </div>
            <div className="sm:w-48">
              <Select
                value={sort}
                onChange={(e) => setSort(e.target.value as ProjectSort)}
                aria-label="Sort projects"
              >
                {PROJECT_SORTS.map((o) => (
                  <option key={o.value} value={o.value}>
                    {o.label}
                  </option>
                ))}
              </Select>
            </div>
            <div className="flex gap-1" role="group" aria-label="View mode">
              <Button
                variant={view === 'grid' ? 'secondary' : 'outline'}
                size="icon"
                aria-label="Grid view"
                aria-pressed={view === 'grid'}
                onClick={() => setView('grid')}
              >
                <LayoutGrid />
              </Button>
              <Button
                variant={view === 'list' ? 'secondary' : 'outline'}
                size="icon"
                aria-label="List view"
                aria-pressed={view === 'list'}
                onClick={() => setView('list')}
              >
                <List />
              </Button>
            </div>
          </div>

          {visible.length === 0 ? (
            <EmptyState
              icon={Search}
              title="No matching projects"
              description="Try a different search term or status filter."
            />
          ) : view === 'grid' ? (
            <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
              {visible.map((project) => (
                <ProjectCard
                  key={project.id}
                  project={project}
                  onEdit={setEditing}
                  onDelete={setDeleting}
                />
              ))}
            </div>
          ) : (
            <Card>
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>Name</TableHead>
                    <TableHead>Status</TableHead>
                    <TableHead>Data sources</TableHead>
                    <TableHead>Created</TableHead>
                    <TableHead>Last updated</TableHead>
                    <TableHead className="text-right">Actions</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {visible.map((project) => (
                    <TableRow key={project.id}>
                      <TableCell className="max-w-xs">
                        <Link
                          to={`/projects/${project.id}`}
                          className="font-medium hover:text-primary hover:underline"
                        >
                          {project.name}
                        </Link>
                        {project.description && (
                          <p className="truncate text-xs text-muted-foreground">
                            {project.description}
                          </p>
                        )}
                      </TableCell>
                      <TableCell>
                        <ProjectStatusBadge status={project.status} />
                      </TableCell>
                      <TableCell className="text-muted-foreground tabular-nums">
                        {project.data_source_count}
                      </TableCell>
                      <TableCell className="text-muted-foreground">
                        {formatDate(project.created_at)}
                      </TableCell>
                      <TableCell className="text-muted-foreground">
                        {formatDate(project.updated_at)}
                      </TableCell>
                      <TableCell>
                        <div className="flex justify-end">
                          <ProjectActionsMenu
                            project={project}
                            onEdit={setEditing}
                            onDelete={setDeleting}
                          />
                        </div>
                      </TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            </Card>
          )}
        </div>
      )}

      <ProjectFormDialog
        open={createOpen}
        onOpenChange={closeCreate}
        onSaved={(p) =>
          toast.success('Project created', {
            description: `“${p.name}” is ready for data sources.`,
            action: { label: 'Open project', to: `/projects/${p.id}` },
          })
        }
      />
      <ProjectFormDialog
        open={editing !== undefined}
        project={editing}
        onOpenChange={(open) => !open && setEditing(undefined)}
        onSaved={() => toast.success('Project updated')}
      />
      <DeleteProjectDialog
        project={deleting}
        onOpenChange={(open) => !open && setDeleting(null)}
        onDeleted={() => toast.success('Project deleted')}
      />
    </>
  )
}
