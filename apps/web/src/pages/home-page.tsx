import { Link } from 'react-router-dom'
import {
  ArrowRight,
  BarChart3,
  Database,
  FolderKanban,
  FolderPlus,
  LayoutTemplate,
  type LucideIcon,
  Upload,
} from 'lucide-react'
import { EmptyState } from '@/components/common/empty-state'
import { ErrorState } from '@/components/common/error-state'
import { PageHeader } from '@/components/common/page-header'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Skeleton } from '@/components/ui/skeleton'
import { UploadStatusBadge } from '@/features/data-sources/data-source-table'
import { useDataSources } from '@/features/data-sources/api'
import { useDashboards } from '@/features/dashboards/api'
import { useProjects } from '@/features/projects/api'
import { ProjectStatusBadge } from '@/features/projects/status-badge'
import { APP_DESCRIPTION, APP_NAME, APP_TAGLINE } from '@/lib/config'
import { formatBytes } from '@/lib/format'
import { formatDate } from '@/lib/utils'

interface QuickAction {
  title: string
  description: string
  icon: LucideIcon
  to: string
}

const QUICK_ACTIONS: QuickAction[] = [
  {
    title: 'Create Project',
    description: 'Start a new business analysis workspace.',
    icon: FolderPlus,
    to: '/projects?new=1',
  },
  {
    title: 'Upload Data',
    description: 'Choose a project, then upload Excel or CSV files.',
    icon: Upload,
    to: '/data-sources',
  },
  {
    title: 'View Projects',
    description: 'Browse and manage all of your projects.',
    icon: FolderKanban,
    to: '/projects',
  },
  {
    title: 'Explore Templates',
    description: 'Preview the planned dashboard template gallery.',
    icon: LayoutTemplate,
    to: '/templates',
  },
]

export function HomePage() {
  const projects = useProjects()
  const sources = useDataSources()
  const dashboards = useDashboards({ page: 1, page_size: 1 })
  const recentProjects = projects.data?.slice(0, 5) ?? []
  const recentFiles = sources.data?.slice(0, 5) ?? []

  const stats = [
    {
      label: 'Projects',
      value: projects.data?.length,
      pending: projects.isPending,
      icon: FolderKanban,
    },
    {
      label: 'Data sources',
      value: sources.data?.length,
      pending: sources.isPending,
      icon: Database,
    },
    {
      label: 'Dashboards',
      value: dashboards.data?.total,
      pending: dashboards.isPending,
      icon: BarChart3,
    },
  ]

  return (
    <>
      <PageHeader
        title={`Welcome to ${APP_NAME}`}
        description={`${APP_DESCRIPTION}. ${APP_TAGLINE}`}
      />

      <section aria-labelledby="quick-actions" className="space-y-3">
        <h2 id="quick-actions" className="text-sm font-semibold">
          Quick actions
        </h2>
        <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
          {QUICK_ACTIONS.map(({ title, description, icon: Icon, to }) => (
            <Link key={title} to={to} className="block rounded-xl">
              <Card className="h-full p-5 transition-colors hover:border-primary/50">
                <div className="flex size-10 shrink-0 items-center justify-center rounded-lg bg-accent text-accent-foreground">
                  <Icon className="size-5" />
                </div>
                <h3 className="mt-4 text-sm font-semibold">{title}</h3>
                <p className="mt-1 text-sm text-muted-foreground">{description}</p>
              </Card>
            </Link>
          ))}
        </div>
      </section>

      <section aria-labelledby="stats" className="space-y-3">
        <h2 id="stats" className="text-sm font-semibold">
          Workspace overview
        </h2>
        {projects.isError ? (
          <ErrorState message={projects.error.message} onRetry={() => void projects.refetch()} />
        ) : (
          <div className="grid gap-4 sm:grid-cols-3">
            {stats.map(({ label, value, pending, icon: Icon }) => (
              <Card key={label} className="p-5">
                <p className="flex items-center gap-2 text-sm text-muted-foreground">
                  <Icon className="size-4" /> {label}
                </p>
                {pending ? (
                  <Skeleton className="mt-2 h-8 w-12" />
                ) : (
                  <p className="mt-1 text-3xl font-semibold tabular-nums">{value ?? '—'}</p>
                )}
              </Card>
            ))}
          </div>
        )}
      </section>

      <div className="grid gap-6 lg:grid-cols-2">
        <Card>
          <CardHeader className="flex-row items-center justify-between">
            <CardTitle>Recent projects</CardTitle>
            <Button variant="ghost" size="sm" asChild>
              <Link to="/projects">
                View all <ArrowRight />
              </Link>
            </Button>
          </CardHeader>
          <CardContent>
            {projects.isPending && <Skeleton className="h-24 w-full" />}
            {projects.data && recentProjects.length === 0 && (
              <EmptyState
                icon={FolderKanban}
                title="No projects yet"
                description="Your most recent projects will appear here."
                action={
                  <Button asChild size="sm">
                    <Link to="/projects?new=1">Create project</Link>
                  </Button>
                }
                className="py-8"
              />
            )}
            {recentProjects.length > 0 && (
              <ul className="divide-y">
                {recentProjects.map((project) => (
                  <li key={project.id} className="flex items-center justify-between gap-3 py-3">
                    <div className="min-w-0">
                      <Link
                        to={`/projects/${project.id}`}
                        className="truncate text-sm font-medium hover:text-primary hover:underline"
                      >
                        {project.name}
                      </Link>
                      <p className="text-xs text-muted-foreground">
                        {project.data_source_count} data sources · Updated{' '}
                        {formatDate(project.updated_at)}
                      </p>
                    </div>
                    <ProjectStatusBadge status={project.status} />
                  </li>
                ))}
              </ul>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="flex-row items-center justify-between">
            <div>
              <CardTitle>Recent uploads</CardTitle>
              <CardDescription>The latest files across your projects.</CardDescription>
            </div>
            <Button variant="ghost" size="sm" asChild>
              <Link to="/data-sources">
                View all <ArrowRight />
              </Link>
            </Button>
          </CardHeader>
          <CardContent>
            {sources.isPending && <Skeleton className="h-24 w-full" />}
            {sources.isError && (
              <ErrorState message={sources.error.message} onRetry={() => void sources.refetch()} />
            )}
            {sources.data && recentFiles.length === 0 && (
              <EmptyState
                icon={Database}
                title="No files uploaded yet"
                description="Uploaded Excel and CSV files will appear here."
                className="py-8"
              />
            )}
            {recentFiles.length > 0 && (
              <ul className="divide-y">
                {recentFiles.map((d) => (
                  <li key={d.id} className="flex items-center justify-between gap-3 py-3">
                    <div className="min-w-0">
                      <p className="truncate text-sm font-medium">{d.original_filename}</p>
                      <p className="text-xs text-muted-foreground">
                        <Link to={`/projects/${d.project_id}`} className="hover:underline">
                          {d.project_name}
                        </Link>{' '}
                        · {formatBytes(d.file_size)} · {formatDate(d.created_at)}
                      </p>
                    </div>
                    <UploadStatusBadge status={d.status} />
                  </li>
                ))}
              </ul>
            )}
          </CardContent>
        </Card>
      </div>
    </>
  )
}
