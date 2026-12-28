import { useState } from 'react'
import { Link, useNavigate, useParams, useSearchParams } from 'react-router-dom'
import { ArrowLeft, BarChart3, Database, HardDrive, Pencil, Trash2, Upload } from 'lucide-react'
import { ErrorState } from '@/components/common/error-state'
import { PageHeader } from '@/components/common/page-header'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Skeleton } from '@/components/ui/skeleton'
import { TabList } from '@/components/ui/tabs'
import { useDataSources } from '@/features/data-sources/api'
import { DashboardGallery } from '@/features/dashboards/gallery'
import { useDashboards } from '@/features/dashboards/api'
import { DataSourceList } from '@/features/data-sources/data-source-list'
import { UploadDropzone } from '@/features/data-sources/upload-dropzone'
import { useProject } from '@/features/projects/api'
import { DeleteProjectDialog } from '@/features/projects/delete-project-dialog'
import { ProjectFormDialog } from '@/features/projects/project-form-dialog'
import { ProjectStatusBadge } from '@/features/projects/status-badge'
import { ApiError } from '@/lib/api-client'
import { formatBytes } from '@/lib/format'
import { toast } from '@/lib/toast-store'
import { formatDateTime } from '@/lib/utils'

export function ProjectDetailPage() {
  const { projectId } = useParams()
  const navigate = useNavigate()
  const { data: project, isPending, isError, error, refetch } = useProject(projectId)
  const [searchParams, setSearchParams] = useSearchParams()
  const tab = ['overview', 'data-sources', 'dashboards'].includes(searchParams.get('tab') ?? '')
    ? (searchParams.get('tab') as string)
    : 'overview'
  const setTab = (value: string) =>
    setSearchParams(value === 'overview' ? {} : { tab: value }, { replace: true })
  const recent = useDataSources(projectId)
  const projectDashboards = useDashboards({ project_id: projectId, page: 1, page_size: 1 })
  const [editOpen, setEditOpen] = useState(false)
  const [deleteOpen, setDeleteOpen] = useState(false)

  const back = (
    <Button variant="ghost" size="sm" asChild className="-ml-2 w-fit">
      <Link to="/projects">
        <ArrowLeft /> All projects
      </Link>
    </Button>
  )

  if (isPending) {
    return (
      <div className="space-y-4" aria-busy="true" aria-label="Loading project">
        {back}
        <Skeleton className="h-8 w-64" />
        <Skeleton className="h-40 w-full" />
      </div>
    )
  }

  if (isError) {
    const notFound = error instanceof ApiError && error.status === 404
    return (
      <div className="space-y-4">
        {back}
        <ErrorState
          title={notFound ? 'Project not found' : 'Could not load project'}
          message={notFound ? 'This project does not exist or was deleted.' : error.message}
          onRetry={notFound ? undefined : () => void refetch()}
        />
      </div>
    )
  }

  return (
    <>
      {back}
      <PageHeader
        title={project.name}
        description={project.description || 'No description provided.'}
        actions={
          <>
            <Button onClick={() => setTab('data-sources')}>
              <Upload /> Upload data source
            </Button>
            <Button variant="outline" onClick={() => setEditOpen(true)}>
              <Pencil /> Edit project
            </Button>
            <Button variant="outline" onClick={() => setDeleteOpen(true)}>
              <Trash2 /> Delete
            </Button>
          </>
        }
      />

      <dl className="flex flex-wrap items-center gap-x-6 gap-y-2 text-sm text-muted-foreground">
        <div className="flex items-center gap-2">
          <dt>Status</dt>
          <dd>
            <ProjectStatusBadge status={project.status} />
          </dd>
        </div>
        <div className="flex gap-2">
          <dt>Created</dt>
          <dd className="font-medium text-foreground">{formatDateTime(project.created_at)}</dd>
        </div>
        <div className="flex gap-2">
          <dt>Last updated</dt>
          <dd className="font-medium text-foreground">{formatDateTime(project.updated_at)}</dd>
        </div>
      </dl>

      <TabList
        label="Project sections"
        value={tab}
        onChange={setTab}
        tabs={[
          { value: 'overview', label: 'Overview' },
          { value: 'data-sources', label: 'Data Sources', badge: project.data_source_count },
          { value: 'dashboards', label: 'Dashboards' },
        ]}
      />

      {tab === 'overview' && (
        <div
          role="tabpanel"
          id="panel-overview"
          aria-labelledby="tab-overview"
          className="space-y-6"
        >
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <Card className="p-5">
              <p className="flex items-center gap-2 text-sm text-muted-foreground">
                <Database className="size-4" /> Data sources
              </p>
              <p className="mt-1 text-3xl font-semibold tabular-nums">
                {project.data_source_count}
              </p>
            </Card>
            <Card className="p-5">
              <p className="flex items-center gap-2 text-sm text-muted-foreground">
                <Upload className="size-4" /> Uploaded files
              </p>
              <p className="mt-1 text-3xl font-semibold tabular-nums">
                {project.data_source_count}
              </p>
            </Card>
            <Card className="p-5">
              <p className="flex items-center gap-2 text-sm text-muted-foreground">
                <HardDrive className="size-4" /> Storage used
              </p>
              <p className="mt-1 text-3xl font-semibold tabular-nums">
                {formatBytes(project.total_file_size)}
              </p>
            </Card>
            <Card className="p-5">
              <p className="flex items-center gap-2 text-sm text-muted-foreground">
                <BarChart3 className="size-4" /> Dashboards
              </p>
              <p className="mt-1 text-3xl font-semibold tabular-nums">
                {projectDashboards.data?.total ?? '—'}
              </p>
            </Card>
          </div>

          <Card>
            <CardHeader>
              <CardTitle>Recent uploads</CardTitle>
              <CardDescription>The latest files attached to this project.</CardDescription>
            </CardHeader>
            <CardContent>
              {recent.data && recent.data.length > 0 ? (
                <ul className="divide-y">
                  {recent.data.slice(0, 5).map((d) => (
                    <li
                      key={d.id}
                      className="flex items-center justify-between gap-3 py-2.5 text-sm"
                    >
                      <span className="truncate font-medium">{d.original_filename}</span>
                      <span className="shrink-0 text-xs text-muted-foreground">
                        {formatBytes(d.file_size)} · {formatDateTime(d.created_at)}
                      </span>
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="text-sm text-muted-foreground">
                  No files uploaded yet. Open the Data Sources tab to add Excel or CSV files.
                </p>
              )}
            </CardContent>
          </Card>
        </div>
      )}

      {tab === 'data-sources' && (
        <div
          role="tabpanel"
          id="panel-data-sources"
          aria-labelledby="tab-data-sources"
          className="space-y-6"
        >
          <UploadDropzone projectId={project.id} />
          <DataSourceList projectId={project.id} />
        </div>
      )}

      {tab === 'dashboards' && (
        <div role="tabpanel" id="panel-dashboards" aria-labelledby="tab-dashboards">
          <div className="mb-3 flex justify-end">
            <Button asChild size="sm">
              <Link to={`/projects/${project.id}/dashboards/new`}>New dashboard</Link>
            </Button>
          </div>
          <DashboardGallery fixedProjectId={project.id} />
        </div>
      )}

      <ProjectFormDialog open={editOpen} onOpenChange={setEditOpen} project={project} />
      <DeleteProjectDialog
        project={deleteOpen ? project : null}
        onOpenChange={setDeleteOpen}
        onDeleted={() => {
          toast.success('Project deleted')
          navigate('/projects', { replace: true })
        }}
      />
    </>
  )
}
