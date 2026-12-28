import { Outlet } from 'react-router-dom'
import { ErrorState } from '@/components/common/error-state'
import { useMe } from '@/features/auth/api'
import { LoginPage } from '@/features/auth/login-page'

/** Everything inside needs a signed-in user; the backend enforces it too, this only decides what to show. */
export function AuthGate() {
  const me = useMe()
  if (me.isPending)
    return (
      <div
        role="status"
        aria-label="Checking session"
        className="h-screen animate-pulse bg-muted"
      />
    )
  if (me.isError)
    return (
      <div className="p-8">
        <ErrorState
          title="Cannot reach NexaBI"
          message={me.error.message}
          onRetry={() => void me.refetch()}
        />
      </div>
    )
  if (!me.data) return <LoginPage />
  return <Outlet />
}
