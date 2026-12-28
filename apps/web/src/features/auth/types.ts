export interface User {
  id: string
  email: string
  display_name: string
  is_admin?: boolean
  mfa_enabled?: boolean
}

export interface Session {
  user: User
  claimed_projects: number
  expires_at: string
}
