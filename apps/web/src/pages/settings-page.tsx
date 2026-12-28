import { Monitor, Moon, Sun, type LucideIcon } from 'lucide-react'
import { PageHeader } from '@/components/common/page-header'
import { Badge } from '@/components/ui/badge'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { DesktopSettingsSection } from '@/features/desktop/desktop-settings-section'
import { AISettingsSection } from '@/features/ai/ai-settings-section'
import { useHealth } from '@/features/health/api'
import { APP_DESCRIPTION, APP_NAME, APP_PHASE, APP_TAGLINE, APP_VERSION } from '@/lib/config'
import { type ThemePreference, useThemeStore } from '@/lib/theme-store'
import { useUiStore } from '@/lib/ui-store'
import { cn } from '@/lib/utils'

const THEMES: { value: ThemePreference; label: string; description: string; icon: LucideIcon }[] = [
  { value: 'light', label: 'Light', description: 'Bright interface', icon: Sun },
  { value: 'dark', label: 'Dark', description: 'Low-light interface', icon: Moon },
  { value: 'system', label: 'System', description: 'Match your device', icon: Monitor },
]

export function SettingsPage() {
  const preference = useThemeStore((s) => s.preference)
  const setPreference = useThemeStore((s) => s.setPreference)
  const collapsed = useUiStore((s) => s.sidebarCollapsed)
  const setCollapsed = useUiStore((s) => s.setSidebarCollapsed)
  const health = useHealth()

  return (
    <>
      <PageHeader title="Settings" description="Manage appearance and application preferences." />

      <Card>
        <CardHeader>
          <CardTitle>Appearance</CardTitle>
          <CardDescription>Choose how NexaBI looks. Saved on this device.</CardDescription>
        </CardHeader>
        <CardContent>
          <div role="radiogroup" aria-label="Theme" className="grid gap-3 sm:grid-cols-3">
            {THEMES.map(({ value, label, description, icon: Icon }) => {
              const selected = preference === value
              return (
                <button
                  key={value}
                  type="button"
                  role="radio"
                  aria-checked={selected}
                  onClick={() => setPreference(value)}
                  className={cn(
                    'flex items-center gap-3 rounded-lg border p-4 text-left transition-colors',
                    selected ? 'border-primary bg-accent' : 'hover:bg-muted',
                  )}
                >
                  <Icon className="size-5 text-primary" />
                  <span>
                    <span className="block text-sm font-medium">{label}</span>
                    <span className="block text-xs text-muted-foreground">{description}</span>
                  </span>
                </button>
              )
            })}
          </div>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Preferences</CardTitle>
          <CardDescription>Basic application behaviour.</CardDescription>
        </CardHeader>
        <CardContent>
          <label className="flex cursor-pointer items-center justify-between gap-4">
            <span>
              <span className="block text-sm font-medium">Collapse sidebar</span>
              <span className="block text-xs text-muted-foreground">
                Show icons only in the navigation sidebar.
              </span>
            </span>
            <input
              type="checkbox"
              checked={collapsed}
              onChange={(e) => setCollapsed(e.target.checked)}
              className="size-4 accent-primary"
            />
          </label>
        </CardContent>
      </Card>

      <DesktopSettingsSection />

      <AISettingsSection />

      <Card>
        <CardHeader>
          <CardTitle>About {APP_NAME}</CardTitle>
          <CardDescription>
            {APP_DESCRIPTION} · {APP_TAGLINE}
          </CardDescription>
        </CardHeader>
        <CardContent>
          <dl className="grid gap-4 text-sm sm:grid-cols-3">
            <div>
              <dt className="text-muted-foreground">Application version</dt>
              <dd className="mt-1 font-medium">{APP_VERSION}</dd>
            </div>
            <div>
              <dt className="text-muted-foreground">Development phase</dt>
              <dd className="mt-1 font-medium">{APP_PHASE}</dd>
            </div>
            <div>
              <dt className="text-muted-foreground">Backend</dt>
              <dd className="mt-1">
                {health.isPending && <Badge variant="secondary">Checking…</Badge>}
                {health.isError && <Badge variant="warning">Unreachable</Badge>}
                {health.data && (
                  <Badge variant="success">
                    {health.data.status} · v{health.data.version}
                  </Badge>
                )}
              </dd>
            </div>
          </dl>
        </CardContent>
      </Card>
    </>
  )
}
