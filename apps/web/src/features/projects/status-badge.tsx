import { Badge } from '@/components/ui/badge'
import type { ProjectStatus } from '@/features/projects/types'

export function ProjectStatusBadge({ status }: { status: ProjectStatus }) {
  return status === 'active' ? (
    <Badge variant="success">Active</Badge>
  ) : (
    <Badge variant="secondary">Archived</Badge>
  )
}
