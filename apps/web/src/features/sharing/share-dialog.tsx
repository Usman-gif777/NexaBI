import { useState } from 'react'
import {
  AlertTriangle,
  Check,
  Copy,
  Link2,
  Loader2,
  RefreshCw,
  Trash2,
  UserPlus,
} from 'lucide-react'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Select } from '@/components/ui/select'
import { TabList } from '@/components/ui/tabs'
import {
  publicLinkUrl,
  useAddShare,
  useCreateLink,
  useRegenerateLink,
  useRemoveShare,
  useRevokeLink,
  useShareAudit,
  useShares,
  useUpdateLink,
  useUpdateShare,
  useShareCandidates,
  MIN_SEARCH,
} from '@/features/sharing/api'
import type { LinkCreated, ShareLink, ShareRole } from '@/features/sharing/types'

const when = (iso: string | null) => (iso ? new Date(iso).toLocaleString() : '—')

const ACTION_LABEL: Record<string, string> = {
  link_created: 'Public link created',
  link_regenerated: 'Public link regenerated',
  link_revoked: 'Public link revoked',
  link_updated: 'Public link settings changed',
  share_granted: 'Access granted',
  share_role_changed: 'Access changed',
  share_revoked: 'Access removed',
  export_requested: 'Export requested',
  public_access: 'Public link opened',
}

export function ShareDialog({
  dashboardId,
  dashboardName,
  onClose,
}: {
  dashboardId: string
  dashboardName: string
  onClose: () => void
}) {
  const [tab, setTab] = useState('people')
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="max-w-2xl">
        <DialogHeader>
          <DialogTitle>Share “{dashboardName}”</DialogTitle>
          <DialogDescription>
            Give people in NexaBI access, or create a read-only link for anyone who has it.
          </DialogDescription>
        </DialogHeader>
        <TabList
          label="Sharing sections"
          value={tab}
          onChange={setTab}
          tabs={[
            { value: 'people', label: 'People' },
            { value: 'link', label: 'Public link' },
            { value: 'activity', label: 'Activity' },
          ]}
        />
        <div className="max-h-[60vh] overflow-y-auto pr-1">
          {tab === 'people' && <PeoplePanel id={dashboardId} />}
          {tab === 'link' && <LinkPanel id={dashboardId} />}
          {tab === 'activity' && <ActivityPanel id={dashboardId} />}
        </div>
      </DialogContent>
    </Dialog>
  )
}

function PanelError({ message }: { message: string }) {
  return (
    <p role="alert" className="flex items-start gap-2 text-sm text-destructive">
      <AlertTriangle className="mt-0.5 size-4 shrink-0" /> {message}
    </p>
  )
}

// ------------------------------------------------------------------ people
function PeoplePanel({ id }: { id: string }) {
  const shares = useShares(id)
  const add = useAddShare(id)
  const update = useUpdateShare(id)
  const remove = useRemoveShare(id)
  const [q, setQ] = useState('')
  const [role, setRole] = useState<ShareRole>('viewer')
  const found = useShareCandidates(id, q)
  const already = new Set(shares.data?.users.map((u) => u.user_id))
  const err = add.error ?? update.error ?? remove.error

  return (
    <div className="space-y-4 py-3">
      <div className="space-y-2">
        <Label htmlFor="share-search">Add a person</Label>
        <div className="flex gap-2">
          <Input
            id="share-search"
            value={q}
            onChange={(e) => setQ(e.target.value)}
            placeholder="Type at least 3 letters of a name or email"
            autoComplete="off"
          />
          <Select
            aria-label="Role for new person"
            value={role}
            onChange={(e) => setRole(e.target.value as ShareRole)}
            className="w-28"
          >
            <option value="viewer">Viewer</option>
            <option value="editor">Editor</option>
          </Select>
        </div>
        <p className="text-xs text-muted-foreground">
          Only people who already have a NexaBI account can be added. Viewers can look at and export
          the dashboard; editors can also change and save it.
        </p>
        {q.trim().length >= MIN_SEARCH && (
          <ul aria-label="Search results" className="divide-y rounded-lg border">
            {found.isError && (
              <li className="p-2 text-sm text-destructive">{found.error.message}</li>
            )}
            {found.isPending && !found.isError && (
              <li className="p-2 text-sm text-muted-foreground">Searching…</li>
            )}
            {found.data?.length === 0 && (
              <li className="p-2 text-sm text-muted-foreground">
                No existing user matches “{q.trim()}”.
              </li>
            )}
            {found.data?.map((u) => (
              <li key={u.id} className="flex items-center justify-between gap-2 p-2">
                <span className="min-w-0 text-sm">
                  <span className="font-medium">{u.display_name}</span>{' '}
                  <span className="text-muted-foreground">{u.email_hint}</span>
                </span>
                {u.has_access || already.has(u.id) ? (
                  <Badge variant="secondary">Has access</Badge>
                ) : (
                  <Button
                    size="sm"
                    disabled={add.isPending}
                    aria-label={`Share with ${u.display_name}`}
                    onClick={() =>
                      add.mutate({ user_id: u.id, role }, { onSuccess: () => setQ('') })
                    }
                  >
                    <UserPlus className="size-4" /> Share
                  </Button>
                )}
              </li>
            ))}
          </ul>
        )}
      </div>
      {err && <PanelError message={err.message} />}
      {shares.isError && <PanelError message={shares.error.message} />}
      <div>
        <h3 className="mb-2 text-sm font-semibold">People with access</h3>
        <ul aria-label="People with access" className="divide-y rounded-lg border">
          <li className="flex items-center justify-between gap-2 p-2 text-sm">
            <span>{shares.data?.owner_name ?? 'Owner'}</span>
            <Badge>Owner</Badge>
          </li>
          {shares.data?.users.map((u) => (
            <li key={u.user_id} className="flex flex-wrap items-center justify-between gap-2 p-2">
              <span className="min-w-0 text-sm">
                <span className="font-medium">{u.display_name}</span>{' '}
                <span className="text-muted-foreground">{u.email}</span>
                <span className="block text-xs text-muted-foreground">
                  Shared by {u.shared_by_name ?? 'unknown'} on {when(u.created_at)}
                </span>
              </span>
              <span className="flex items-center gap-2">
                <Select
                  aria-label={`Role for ${u.display_name}`}
                  value={u.role}
                  onChange={(e) =>
                    update.mutate({ user_id: u.user_id, role: e.target.value as ShareRole })
                  }
                  className="w-28"
                >
                  <option value="viewer">Viewer</option>
                  <option value="editor">Editor</option>
                </Select>
                <Button
                  size="icon"
                  variant="ghost"
                  aria-label={`Remove access for ${u.display_name}`}
                  onClick={() => remove.mutate(u.user_id)}
                >
                  <Trash2 className="size-4" />
                </Button>
              </span>
            </li>
          ))}
          {shares.data?.users.length === 0 && (
            <li className="p-2 text-sm text-muted-foreground">Not shared with anyone yet.</li>
          )}
        </ul>
      </div>
    </div>
  )
}

// ------------------------------------------------------------------ public link
function LinkPanel({ id }: { id: string }) {
  const shares = useShares(id)
  const create = useCreateLink(id)
  const update = useUpdateLink(id)
  const regen = useRegenerateLink(id)
  const revoke = useRevokeLink(id)
  // The raw token exists only here, in memory, from the moment it is created until this panel closes.
  const [fresh, setFresh] = useState<LinkCreated | null>(null)
  const [days, setDays] = useState('7')
  const [password, setPassword] = useState('')
  const [confirming, setConfirming] = useState<'revoke' | 'regenerate' | null>(null)
  const link: ShareLink | undefined = shares.data?.links.find((l) => l.status !== 'revoked')
  const err = create.error ?? update.error ?? regen.error ?? revoke.error

  const onCreate = () =>
    create.mutate(
      {
        expires_in_days: days === 'never' ? null : Number(days),
        password: password.trim() ? password : null,
      },
      {
        onSuccess: (l) => {
          setFresh(l)
          setPassword('')
        },
      },
    )

  return (
    <div className="space-y-4 py-3">
      {shares.isError && <PanelError message={shares.error.message} />}
      {err && <PanelError message={err.message} />}
      {!link && (
        <div className="space-y-3">
          <p className="text-sm text-muted-foreground">
            A public link lets anyone who has it view this dashboard read-only, without an account.
            Only you can create or revoke it. Treat the link like a password.
          </p>
          <div className="grid gap-3 sm:grid-cols-2">
            <div className="space-y-1.5">
              <Label htmlFor="link-expiry">Expires</Label>
              <Select id="link-expiry" value={days} onChange={(e) => setDays(e.target.value)}>
                <option value="1">In 1 day</option>
                <option value="7">In 7 days</option>
                <option value="30">In 30 days</option>
                <option value="90">In 90 days</option>
                <option value="never">Never</option>
              </Select>
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="link-password">Password (optional)</Label>
              <Input
                id="link-password"
                type="password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                autoComplete="new-password"
                placeholder="At least 8 characters"
              />
            </div>
          </div>
          <Button onClick={onCreate} disabled={create.isPending}>
            {create.isPending ? (
              <Loader2 className="size-4 animate-spin" />
            ) : (
              <Link2 className="size-4" />
            )}{' '}
            Create public link
          </Button>
        </div>
      )}
      {fresh && link && fresh.id === link.id && <FreshLink created={fresh} />}
      {link && (
        <div className="space-y-3 rounded-lg border p-3">
          <div className="flex flex-wrap items-center gap-2">
            <Badge variant={link.status === 'active' ? 'default' : 'secondary'}>
              {link.status === 'active'
                ? 'Active'
                : link.status === 'disabled'
                  ? 'Paused'
                  : 'Expired'}
            </Badge>
            {link.has_password && <Badge variant="secondary">Password protected</Badge>}
            <span className="text-xs text-muted-foreground">
              Created {when(link.created_at)} by {link.created_by_name ?? 'unknown'}
            </span>
          </div>
          <dl className="grid gap-x-4 gap-y-1 text-sm sm:grid-cols-2">
            <dt className="text-muted-foreground">Expires</dt>
            <dd>{link.expires_at ? when(link.expires_at) : 'Never'}</dd>
            <dt className="text-muted-foreground">Opened</dt>
            <dd>
              {link.access_count} time{link.access_count === 1 ? '' : 's'}
              {link.last_accessed_at ? `, last ${when(link.last_accessed_at)}` : ''}
            </dd>
          </dl>
          {!(fresh && fresh.id === link.id) && (
            <p className="text-xs text-muted-foreground">
              For security the link address is shown only once, when it is created. To get a new
              address, regenerate the link (the old one stops working).
            </p>
          )}
          <div className="flex flex-wrap gap-2">
            <Button
              size="sm"
              variant="outline"
              disabled={update.isPending}
              onClick={() => update.mutate({ linkId: link.id, body: { enabled: !link.enabled } })}
            >
              {link.enabled ? 'Pause link' : 'Resume link'}
            </Button>
            {link.has_password && (
              <Button
                size="sm"
                variant="outline"
                onClick={() => update.mutate({ linkId: link.id, body: { clear_password: true } })}
              >
                Remove password
              </Button>
            )}
            {confirming === 'regenerate' ? (
              <>
                <Button
                  size="sm"
                  disabled={regen.isPending}
                  onClick={() =>
                    regen.mutate(link.id, {
                      onSuccess: (l) => {
                        setFresh(l)
                        setConfirming(null)
                      },
                    })
                  }
                >
                  Confirm: old link stops working
                </Button>
                <Button size="sm" variant="ghost" onClick={() => setConfirming(null)}>
                  Cancel
                </Button>
              </>
            ) : (
              <Button size="sm" variant="outline" onClick={() => setConfirming('regenerate')}>
                <RefreshCw className="size-4" /> Regenerate
              </Button>
            )}
            {confirming === 'revoke' ? (
              <>
                <Button
                  size="sm"
                  variant="destructive"
                  disabled={revoke.isPending}
                  onClick={() =>
                    revoke.mutate(link.id, {
                      onSuccess: () => {
                        setFresh(null)
                        setConfirming(null)
                      },
                    })
                  }
                >
                  Confirm revoke
                </Button>
                <Button size="sm" variant="ghost" onClick={() => setConfirming(null)}>
                  Cancel
                </Button>
              </>
            ) : (
              <Button size="sm" variant="outline" onClick={() => setConfirming('revoke')}>
                Revoke link
              </Button>
            )}
          </div>
        </div>
      )}
    </div>
  )
}

function FreshLink({ created }: { created: LinkCreated }) {
  const url = publicLinkUrl(created.token)
  const [state, setState] = useState<'idle' | 'copied' | 'failed'>('idle')
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(url)
      setState('copied')
    } catch {
      setState('failed')
    }
  }
  return (
    <div className="space-y-2 rounded-lg border border-primary/40 bg-accent p-3" role="status">
      <p className="text-sm font-medium">Your link is ready. Copy it now: it is shown only once.</p>
      <div className="flex gap-2">
        <Input
          readOnly
          value={url}
          aria-label="Public link"
          onFocus={(e) => e.currentTarget.select()}
        />
        <Button onClick={() => void copy()}>
          {state === 'copied' ? <Check className="size-4" /> : <Copy className="size-4" />}{' '}
          {state === 'copied' ? 'Copied' : 'Copy link'}
        </Button>
      </div>
      {state === 'failed' && (
        <p role="alert" className="text-sm text-destructive">
          Your browser blocked copying. Select the address above and copy it manually.
        </p>
      )}
    </div>
  )
}

// ------------------------------------------------------------------ activity
function ActivityPanel({ id }: { id: string }) {
  const audit = useShareAudit(id, true)
  return (
    <div className="space-y-2 py-3">
      {audit.isPending && <p className="text-sm text-muted-foreground">Loading…</p>}
      {audit.isError && <PanelError message={audit.error.message} />}
      {audit.data?.length === 0 && (
        <p className="text-sm text-muted-foreground">No sharing activity yet.</p>
      )}
      <ul aria-label="Sharing activity" className="divide-y rounded-lg border">
        {audit.data?.map((a) => (
          <li key={a.id} className="p-2 text-sm">
            <span className="font-medium">{ACTION_LABEL[a.action] ?? a.action}</span>
            {a.target_name ? ` · ${a.target_name}` : ''}
            <span className="block text-xs text-muted-foreground">
              {a.actor_name ?? 'Someone with the link'} · {when(a.created_at)}
              {a.detail ? ` · ${a.detail}` : ''}
            </span>
          </li>
        ))}
      </ul>
    </div>
  )
}
