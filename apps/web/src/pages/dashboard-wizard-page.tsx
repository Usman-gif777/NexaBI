import { useParams } from 'react-router-dom'
import { PageHeader } from '@/components/common/page-header'
import { DashboardCreationWizard } from '@/features/dashboards/wizard'

export function DashboardWizardPage() {
  const { projectId } = useParams()
  return (
    <>
      <PageHeader
        title="Create dashboard"
        description="Choose a worksheet, KPIs, dimensions and measures. NexaBI recommends charts by fixed rules; every value is calculated from your data."
      />
      <DashboardCreationWizard initialProjectId={projectId} />
    </>
  )
}
