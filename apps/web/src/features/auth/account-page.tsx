import { PageHeader } from '@/components/common/page-header'
import { ChangePasswordCard } from '@/features/auth/change-password-card'
import { TwoFactorCard } from '@/features/auth/two-factor-card'
import { useMe } from '@/features/auth/api'

export function AccountPage() {
  const me = useMe()
  return (
    <div className="space-y-6">
      <PageHeader
        title="Account"
        description={me.data ? `${me.data.display_name} · ${me.data.email}` : ''}
      />
      <ChangePasswordCard />
      <TwoFactorCard />
    </div>
  )
}
