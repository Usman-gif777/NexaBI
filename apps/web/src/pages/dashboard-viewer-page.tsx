import { useParams } from 'react-router-dom'
import { LayoutDashboard } from 'lucide-react'
import { EmptyState } from '@/components/common/empty-state'
import { ErrorState } from '@/components/common/error-state'
import { Skeleton } from '@/components/ui/skeleton'
import { ApiError } from '@/lib/api-client'
import { describeError } from '@/features/calculations/utils'
import { useDashboard } from '@/features/dashboards/api'
import { useDashboardAccess } from '@/features/sharing/api'
import { DashboardEditor } from '@/features/dashboards/builder/dashboard-editor'

export function DashboardViewerPage() {
  const { dashboardId } = useParams()
  const dash = useDashboard(dashboardId)
  const access = useDashboardAccess(dashboardId)
  if (dash.isPending || (dash.isSuccess && access.isPending))
    return <Skeleton className="h-64" aria-label="Loading dashboard" />
  if (dash.isError) {
    const gone = dash.error instanceof ApiError && dash.error.status === 404
    return (
      <ErrorState
        title={gone ? 'Dashboard not found' : 'Could not load the dashboard'}
        message={gone ? 'It may have been deleted.' : describeError(dash.error)}
        onRetry={gone ? undefined : () => void dash.refetch()}
      />
    )
  }
  if (access.isError) {
    return (
      <ErrorState
        title="Could not check your access"
        message={describeError(access.error)}
        onRetry={() => void access.refetch()}
      />
    )
  }
  if (dash.data.pages.length === 0) {
    return (
      <EmptyState
        icon={LayoutDashboard}
        title="This dashboard has no pages"
        description="Generate a new dashboard from the wizard."
      />
    )
  }
  return (
    <DashboardEditor
      key={dash.data.id}
      dashboard={dash.data}
      access={access.data!}
      fetchLatest={async () => (await dash.refetch()).data ?? dash.data}
    />
  )
}
