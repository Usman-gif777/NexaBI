import { useQuery } from '@tanstack/react-query'
import { Badge } from '@/components/ui/badge'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { desktopInfo, isDesktop } from '@/lib/desktop'

/** Shown only inside the Windows desktop app. Paths are the user's own data folders (no keys, secrets or tokens). */
export function DesktopSettingsSection() {
  const desktop = isDesktop()
  const info = useQuery({
    queryKey: ['desktop', 'info'],
    queryFn: desktopInfo,
    enabled: desktop,
    staleTime: 10_000,
    retry: false,
  })
  if (!desktop) return null
  return (
    <Card data-testid="desktop-settings">
      <CardHeader>
        <CardTitle>Desktop app</CardTitle>
        <CardDescription>
          NexaBI runs its analytics engine on this computer. Your workbooks and dashboards are
          stored in your Windows user profile and stay when you update or uninstall the app.
        </CardDescription>
      </CardHeader>
      <CardContent className="space-y-3 text-sm">
        {info.isError && (
          <p role="alert" className="text-destructive">
            Could not read the desktop information.
          </p>
        )}
        {info.data && (
          <dl className="grid gap-x-6 gap-y-2 sm:grid-cols-[10rem_1fr]">
            <dt className="text-muted-foreground">App version</dt>
            <dd>{info.data.version}</dd>
            <dt className="text-muted-foreground">Local engine</dt>
            <dd>
              <Badge variant={info.data.backend_running ? 'success' : 'warning'}>
                {info.data.backend_running ? 'Running' : 'Stopped'}
              </Badge>
            </dd>
            <dt className="text-muted-foreground">Data folder</dt>
            <dd className="font-mono text-xs break-all">{info.data.data_dir}</dd>
            <dt className="text-muted-foreground">Log folder</dt>
            <dd className="font-mono text-xs break-all">{info.data.log_dir}</dd>
          </dl>
        )}
        <p className="text-muted-foreground">
          Everything except AI works without an internet connection. AI features need a network
          connection and a configured provider; when either is missing, NexaBI says so instead of
          pretending.
        </p>
      </CardContent>
    </Card>
  )
}
