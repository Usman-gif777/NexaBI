import { useState, type FormEvent } from 'react'
import { PageHeader } from '@/components/common/page-header'
import { ErrorState } from '@/components/common/error-state'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Select } from '@/components/ui/select'
import { Skeleton } from '@/components/ui/skeleton'
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@/components/ui/table'
import {
  useAdminUsers,
  useAudit,
  useResetMfa,
  useResetPassword,
  useSystem,
  useUpdateUser,
} from '@/features/admin/api'
import { useMe } from '@/features/auth/api'
import { OrganizationsCard } from '@/features/organizations/organizations-card'

const when = (s: string | null) => (s ? new Date(s).toLocaleString() : '—')

/** Administrator area. The backend enforces ADMIN on every call; this page is only hidden from other people. */
export function AdminPage() {
  const me = useMe()
  if (me.isPending) return <Skeleton className="h-40" aria-label="Loading" />
  if (!me.data?.is_admin)
    return <ErrorState title="Administrators only" message="You do not have access to this area." />
  return (
    <div className="space-y-6">
      <PageHeader title="Administration" description="Accounts, audit trail and system health." />
      <SystemCard />
      <UsersCard selfId={me.data.id} />
      <OrganizationsCard />
      <AuditCard />
    </div>
  )
}

function SystemCard() {
  const q = useSystem()
  return (
    <Card>
      <CardHeader>
        <CardTitle>System</CardTitle>
        <CardDescription>Counts and statuses only. No workbook data is collected.</CardDescription>
      </CardHeader>
      <CardContent>
        {q.isPending && <Skeleton className="h-24" />}
        {q.isError && (
          <p role="alert" className="text-sm text-destructive">
            {q.error.message}
          </p>
        )}
        {q.data && (
          <dl
            className="grid gap-x-6 gap-y-2 text-sm sm:grid-cols-[12rem_1fr]"
            data-testid="system-overview"
          >
            <dt className="text-muted-foreground">Version</dt>
            <dd>
              {q.data.app.version} ({q.data.app.environment})
            </dd>
            <dt className="text-muted-foreground">Database</dt>
            <dd>
              <Badge variant={q.data.database.ok ? 'success' : 'warning'}>
                {q.data.database.ok ? 'Healthy' : 'Not answering'}
              </Badge>{' '}
              {q.data.database.dialect}{' '}
              {q.data.database.revision && `· revision ${q.data.database.revision}`}
            </dd>
            <dt className="text-muted-foreground">Storage</dt>
            <dd>
              <Badge variant={q.data.storage.ok ? 'success' : 'warning'}>
                {q.data.storage.ok ? 'Writable' : 'Not writable'}
              </Badge>
            </dd>
            <dt className="text-muted-foreground">Last backup</dt>
            <dd>
              {q.data.backup.last_backup_at ? when(q.data.backup.last_backup_at) : 'None found'}{' '}
              {q.data.backup.stale && <Badge variant="warning">Out of date</Badge>}
            </dd>
            <dt className="text-muted-foreground">Accounts</dt>
            <dd>
              {q.data.accounts.total} total · {q.data.accounts.admins} administrators ·{' '}
              {q.data.accounts.active_sessions} active sessions
            </dd>
            <dt className="text-muted-foreground">Requests since start</dt>
            <dd>
              {q.data.http.requests} · server-error rate{' '}
              {(q.data.http.server_error_rate * 100).toFixed(2)}% · mean{' '}
              {q.data.http.mean_latency_ms} ms
            </dd>
            <dt className="text-muted-foreground">Exports (24 h)</dt>
            <dd>
              {Object.entries(q.data.exports_last_24h)
                .map(([k, v]) => `${v} ${k}`)
                .join(', ') || 'none'}
            </dd>
            <dt className="text-muted-foreground">AI</dt>
            <dd>
              {q.data.ai.enabled ? 'Enabled' : 'Disabled'} · {q.data.ai.requests_this_month}{' '}
              requests this month
            </dd>
            <dt className="text-muted-foreground">Registration</dt>
            <dd>
              {q.data.security.registration} · secure cookies{' '}
              {q.data.security.cookie_secure ? 'on' : 'off'}
            </dd>
          </dl>
        )}
      </CardContent>
    </Card>
  )
}

function UsersCard({ selfId }: { selfId: string }) {
  const users = useAdminUsers()
  const update = useUpdateUser()
  const reset = useResetPassword()
  const resetMfa = useResetMfa()
  const [resetFor, setResetFor] = useState<string | null>(null)
  const [pw, setPw] = useState('')
  const error = update.error ?? reset.error ?? resetMfa.error

  function submitReset(e: FormEvent) {
    e.preventDefault()
    if (!resetFor) return
    reset.mutate(
      { id: resetFor, new_password: pw },
      {
        onSuccess: () => {
          setResetFor(null)
          setPw('')
        },
      },
    )
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle>Accounts</CardTitle>
        <CardDescription>
          Deactivating signs a person out immediately. There is no e-mail delivery: to reset a
          password, set a new one here and give it to the person; they should change it after
          signing in.
        </CardDescription>
      </CardHeader>
      <CardContent className="space-y-3">
        {error && (
          <p role="alert" className="text-sm text-destructive">
            {error.message}
          </p>
        )}
        {users.isPending && <Skeleton className="h-24" />}
        {users.isError && (
          <p role="alert" className="text-sm text-destructive">
            {users.error.message}
          </p>
        )}
        {users.data && (
          <Table aria-label="Accounts">
            <TableHeader>
              <TableRow>
                <TableHead>Name</TableHead>
                <TableHead>Email</TableHead>
                <TableHead>Last sign-in</TableHead>
                <TableHead>Status</TableHead>
                <TableHead className="text-right">Actions</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {users.data.map((u) => (
                <TableRow key={u.id}>
                  <TableCell>
                    {u.display_name}
                    {u.id === selfId && ' (you)'}
                  </TableCell>
                  <TableCell>{u.email}</TableCell>
                  <TableCell>{when(u.last_login_at)}</TableCell>
                  <TableCell className="space-x-1">
                    {u.is_admin && <Badge>Administrator</Badge>}
                    {!u.is_active && <Badge variant="warning">Deactivated</Badge>}
                  </TableCell>
                  <TableCell className="space-x-2 text-right">
                    <Button
                      size="sm"
                      variant="outline"
                      disabled={update.isPending || (u.id === selfId && u.is_active)}
                      onClick={() => update.mutate({ id: u.id, body: { is_active: !u.is_active } })}
                    >
                      {u.is_active ? 'Deactivate' : 'Reactivate'}
                    </Button>
                    <Button
                      size="sm"
                      variant="outline"
                      disabled={update.isPending}
                      onClick={() => update.mutate({ id: u.id, body: { is_admin: !u.is_admin } })}
                    >
                      {u.is_admin ? 'Remove admin' : 'Make admin'}
                    </Button>
                    <Button
                      size="sm"
                      variant="outline"
                      onClick={() => {
                        setResetFor(u.id)
                        setPw('')
                      }}
                      aria-label={`Reset password for ${u.display_name}`}
                    >
                      Reset password
                    </Button>
                    {u.mfa_enabled && (
                      <Button
                        size="sm"
                        variant="outline"
                        disabled={resetMfa.isPending}
                        onClick={() => resetMfa.mutate(u.id)}
                        aria-label={`Turn off two-factor for ${u.display_name}`}
                      >
                        Reset two-factor
                      </Button>
                    )}
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        )}
        {resetFor && (
          <form onSubmit={submitReset} aria-label="Reset password" className="flex items-end gap-2">
            <div className="space-y-1.5">
              <Label htmlFor="admin-new-pw">New password (min 8 characters)</Label>
              <Input
                id="admin-new-pw"
                type="password"
                minLength={8}
                required
                value={pw}
                onChange={(e) => setPw(e.target.value)}
                autoComplete="new-password"
              />
            </div>
            <Button type="submit" disabled={reset.isPending}>
              Set password
            </Button>
            <Button type="button" variant="ghost" onClick={() => setResetFor(null)}>
              Cancel
            </Button>
          </form>
        )}
      </CardContent>
    </Card>
  )
}

function AuditCard() {
  const [outcome, setOutcome] = useState('')
  const [action, setAction] = useState('')
  const q = useAudit(outcome, action)
  return (
    <Card>
      <CardHeader>
        <CardTitle>Audit trail</CardTitle>
        <CardDescription>
          Who did what. Passwords, tokens and workbook data are never recorded.
        </CardDescription>
      </CardHeader>
      <CardContent className="space-y-3">
        <div className="flex flex-wrap gap-3">
          <div className="space-y-1.5">
            <Label htmlFor="audit-action">Action starts with</Label>
            <Input
              id="audit-action"
              placeholder="e.g. auth."
              value={action}
              onChange={(e) => setAction(e.target.value)}
            />
          </div>
          <div className="space-y-1.5">
            <Label htmlFor="audit-outcome">Outcome</Label>
            <Select id="audit-outcome" value={outcome} onChange={(e) => setOutcome(e.target.value)}>
              <option value="">All</option>
              <option value="success">Success</option>
              <option value="denied">Denied</option>
              <option value="failed">Failed</option>
            </Select>
          </div>
        </div>
        {q.isPending && <Skeleton className="h-24" />}
        {q.isError && (
          <p role="alert" className="text-sm text-destructive">
            {q.error.message}
          </p>
        )}
        {q.data?.length === 0 && (
          <p className="text-sm text-muted-foreground">No matching events.</p>
        )}
        {q.data && q.data.length > 0 && (
          <Table aria-label="Audit trail">
            <TableHeader>
              <TableRow>
                <TableHead>When</TableHead>
                <TableHead>Who</TableHead>
                <TableHead>Action</TableHead>
                <TableHead>Outcome</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {q.data.map((r) => (
                <TableRow key={r.id}>
                  <TableCell>{when(r.created_at)}</TableCell>
                  <TableCell>{r.actor_name ?? 'Not signed in'}</TableCell>
                  <TableCell>{r.action}</TableCell>
                  <TableCell>
                    <Badge variant={r.outcome === 'success' ? 'success' : 'warning'}>
                      {r.outcome}
                    </Badge>
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        )}
      </CardContent>
    </Card>
  )
}
