export type ShareRole = 'viewer' | 'editor'
export type LinkStatus = 'active' | 'expired' | 'revoked' | 'disabled'

export interface DashboardAccess {
  role: 'owner' | 'editor' | 'viewer'
  can_edit: boolean
  can_manage: boolean
}

export interface ShareUser {
  user_id: string
  email: string
  display_name: string
  role: ShareRole
  shared_by_name: string | null
  created_at: string
  updated_at: string
}

export interface ShareLink {
  id: string
  status: LinkStatus
  enabled: boolean
  has_password: boolean
  expires_at: string | null
  created_at: string
  created_by_name: string | null
  last_accessed_at: string | null
  access_count: number
}

/** Returned once, when a link is created or regenerated. `token` is never available again. */
export interface LinkCreated extends ShareLink {
  token: string
}

export interface Shares {
  owner_name: string | null
  users: ShareUser[]
  links: ShareLink[]
}

export interface AuditEntry {
  id: string
  action: string
  actor_name: string | null
  target_name: string | null
  detail: string
  created_at: string
}

export interface ShareCandidate {
  id: string
  display_name: string
  email_hint: string
  has_access: boolean
}
