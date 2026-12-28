import { Link } from 'react-router-dom'
import { Database } from 'lucide-react'
import { Card } from '@/components/ui/card'
import { ProjectActionsMenu } from '@/features/projects/project-actions-menu'
import { ProjectStatusBadge } from '@/features/projects/status-badge'
import type { Project } from '@/features/projects/types'
import { formatDate } from '@/lib/utils'

interface ProjectCardProps {
  project: Project
  onEdit: (project: Project) => void
  onDelete: (project: Project) => void
}

export function ProjectCard({ project, onEdit, onDelete }: ProjectCardProps) {
  return (
    <Card className="flex flex-col gap-3 p-5">
      <div className="flex items-start justify-between gap-2">
        <Link
          to={`/projects/${project.id}`}
          className="min-w-0 text-base font-semibold hover:text-primary hover:underline"
        >
          <span className="line-clamp-2">{project.name}</span>
        </Link>
        <ProjectActionsMenu project={project} onEdit={onEdit} onDelete={onDelete} />
      </div>
      <p className="line-clamp-2 min-h-10 text-sm text-muted-foreground">
        {project.description || 'No description.'}
      </p>
      <div className="flex items-center justify-between gap-2">
        <ProjectStatusBadge status={project.status} />
        <span className="flex items-center gap-1.5 text-xs text-muted-foreground">
          <Database className="size-3.5" />
          {project.data_source_count}{' '}
          {project.data_source_count === 1 ? 'data source' : 'data sources'}
        </span>
      </div>
      <dl className="grid grid-cols-2 gap-2 border-t pt-3 text-xs text-muted-foreground">
        <div>
          <dt>Created</dt>
          <dd className="mt-0.5 text-foreground">{formatDate(project.created_at)}</dd>
        </div>
        <div>
          <dt>Updated</dt>
          <dd className="mt-0.5 text-foreground">{formatDate(project.updated_at)}</dd>
        </div>
      </dl>
    </Card>
  )
}
