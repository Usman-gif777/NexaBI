import { useParams } from 'react-router-dom'
import { PublicViewer } from '@/features/sharing/public-viewer'

/** `/shared/:token` — outside the signed-in layout: no sidebar, no navigation into the workspace. */
export function SharedDashboardPage() {
  const { token = '' } = useParams()
  return <PublicViewer token={token} />
}
