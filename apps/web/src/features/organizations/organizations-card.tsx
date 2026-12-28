import { useState, type FormEvent } from 'react'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Select } from '@/components/ui/select'
import { Skeleton } from '@/components/ui/skeleton'
import { useAdminUsers } from '@/features/admin/api'
import {
  useAddMember,
  useAllOrganizations,
  useCreateOrganization,
  useOrgMembers,
  useRemoveMember,
  useSetMemberRole,
  type OrgRole,
} from '@/features/organizations/api'

/** System-administrator view: create organizations and manage who belongs to them. The backend enforces every rule. */
export function OrganizationsCard() {
  const orgs = useAllOrganizations()
  const users = useAdminUsers()
  const create = useCreateOrganization()
  const [name, setName] = useState('')
  const [firstAdmin, setFirstAdmin] = useState('')
  const [open, setOpen] = useState<string | null>(null)

  function submit(e: FormEvent) {
    e.preventDefault()
    create.mutate(
      { name: name.trim(), first_admin_user_id: firstAdmin || undefined },
      {
        onSuccess: (o) => {
          setName('')
          setFirstAdmin('')
          setOpen(o.id)
        },
      },
    )
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle>Organizations</CardTitle>
        <CardDescription>
          Projects created inside an organization can only be shared with its members.
        </CardDescription>
      </CardHeader>
      <CardContent className="space-y-4">
        <form onSubmit={submit} className="grid gap-3 sm:grid-cols-[1fr_1fr_auto] sm:items-end">
          <div className="grid gap-1">
            <Label htmlFor="org-name">Organization name</Label>
            <Input
              id="org-name"
              value={name}
              onChange={(e) => setName(e.target.value)}
              maxLength={120}
            />
          </div>
          <div className="grid gap-1">
            <Label htmlFor="org-admin">First administrator (optional)</Label>
            <Select
              id="org-admin"
              value={firstAdmin}
              onChange={(e) => setFirstAdmin(e.target.value)}
            >
              <option value="">None yet</option>
              {users.data
                ?.filter((u) => u.is_active)
                .map((u) => (
                  <option key={u.id} value={u.id}>
                    {u.display_name} ({u.email})
                  </option>
                ))}
            </Select>
          </div>
          <Button type="submit" disabled={!name.trim() || create.isPending}>
            Create organization
          </Button>
        </form>
        {create.isError && (
          <p role="alert" className="text-sm text-destructive">
            {create.error.message}
          </p>
        )}
        {orgs.isPending && <Skeleton className="h-16" />}
        {orgs.data?.length === 0 && (
          <p className="text-sm text-muted-foreground">No organizations yet.</p>
        )}
        <ul className="divide-y rounded-md border" data-testid="org-list">
          {orgs.data?.map((o) => (
            <li key={o.id} className="p-3">
              <div className="flex items-center justify-between gap-2">
                <span className="text-sm">
                  <strong>{o.name}</strong> · {o.members} members · {o.projects} projects
                </span>
                <Button
                  variant="outline"
                  size="sm"
                  onClick={() => setOpen(open === o.id ? null : o.id)}
                >
                  {open === o.id ? 'Hide members' : 'Manage members'}
                </Button>
              </div>
              {open === o.id && <Members orgId={o.id} />}
            </li>
          ))}
        </ul>
      </CardContent>
    </Card>
  )
}

function Members({ orgId }: { orgId: string }) {
  const members = useOrgMembers(orgId)
  const users = useAdminUsers()
  const add = useAddMember()
  const setRole = useSetMemberRole()
  const remove = useRemoveMember()
  const [pick, setPick] = useState('')
  const [role, setNewRole] = useState<OrgRole>('member')
  const inOrg = new Set(members.data?.map((m) => m.user_id))
  const error = add.error ?? setRole.error ?? remove.error

  return (
    <div className="mt-3 space-y-3">
      {members.isPending && <Skeleton className="h-10" />}
      <ul className="space-y-1 text-sm">
        {members.data?.map((m) => (
          <li key={m.user_id} className="flex items-center gap-2">
            <span className="flex-1">
              {m.display_name} <span className="text-muted-foreground">{m.email}</span>
            </span>
            <Select
              aria-label={`Role of ${m.display_name}`}
              value={m.role}
              onChange={(e) =>
                setRole.mutate({ org: orgId, user_id: m.user_id, role: e.target.value as OrgRole })
              }
            >
              <option value="member">Member</option>
              <option value="admin">Administrator</option>
            </Select>
            <Button
              variant="outline"
              size="sm"
              onClick={() => remove.mutate({ org: orgId, user_id: m.user_id })}
            >
              Remove
            </Button>
          </li>
        ))}
      </ul>
      <div className="flex flex-wrap items-center gap-2">
        <Select aria-label="Person to add" value={pick} onChange={(e) => setPick(e.target.value)}>
          <option value="">Choose a person…</option>
          {users.data
            ?.filter((u) => u.is_active && !inOrg.has(u.id))
            .map((u) => (
              <option key={u.id} value={u.id}>
                {u.display_name} ({u.email})
              </option>
            ))}
        </Select>
        <Select
          aria-label="Role for new member"
          value={role}
          onChange={(e) => setNewRole(e.target.value as OrgRole)}
        >
          <option value="member">Member</option>
          <option value="admin">Administrator</option>
        </Select>
        <Button
          size="sm"
          disabled={!pick || add.isPending}
          onClick={() =>
            add.mutate({ org: orgId, user_id: pick, role }, { onSuccess: () => setPick('') })
          }
        >
          Add
        </Button>
      </div>
      {error && (
        <p role="alert" className="text-sm text-destructive">
          {error.message}
        </p>
      )}
    </div>
  )
}
