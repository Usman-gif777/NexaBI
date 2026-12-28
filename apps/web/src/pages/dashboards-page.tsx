import { Link } from 'react-router-dom'
import { Plus } from 'lucide-react'
import { PageHeader } from '@/components/common/page-header'
import { Button } from '@/components/ui/button'
import { DashboardGallery } from '@/features/dashboards/gallery'

export function DashboardsPage() {
  return (
    <>
      <PageHeader
        title="My Dashboards"
        description="All dashboards across your projects."
        actions={
          <Button asChild>
            <Link to="/dashboards/new">
              <Plus className="size-4" /> Create dashboard
            </Link>
          </Button>
        }
      />
      <DashboardGallery />
    </>
  )
}
