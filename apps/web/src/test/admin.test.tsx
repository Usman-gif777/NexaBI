import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { AdminPage } from '@/features/admin/admin-page'
import { ChangePasswordCard } from '@/features/auth/change-password-card'
import { FakeBackend } from '@/test/fake-backend'

let backend: FakeBackend
beforeEach(() => {
  backend = new FakeBackend()
  backend.install()
})
afterEach(() => vi.unstubAllGlobals())
const wrap = (ui: React.ReactNode) =>
  render(
    <QueryClientProvider
      client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}
    >
      {ui}
    </QueryClientProvider>,
  )
const route = (m: string, p: RegExp, h: (x: RegExpMatchArray, b: unknown) => Response) =>
  backend.routes.push({ method: m, pattern: p, handle: h })

const users = [
  {
    id: 'u1',
    email: 'o@x.co',
    display_name: 'Olivia',
    is_admin: true,
    is_active: true,
    last_login_at: null,
  },
  {
    id: 'u2',
    email: 'v@x.co',
    display_name: 'Vera',
    is_admin: false,
    is_active: true,
    last_login_at: null,
  },
]

describe('Administration', () => {
  it('is closed to people who are not administrators and never calls the admin API', async () => {
    backend.me = { id: 'u2', email: 'v@x.co', display_name: 'Vera', is_admin: false }
    wrap(<AdminPage />)
    expect(await screen.findByText('Administrators only')).toBeInTheDocument()
    expect(backend.requests.some((r) => r.includes('/admin/'))).toBe(false)
  })

  it('shows system health, accounts and the audit trail, and deactivates through the API', async () => {
    backend.me = { id: 'u1', email: 'o@x.co', display_name: 'Olivia', is_admin: true }
    route('GET', /^\/admin\/system$/, () =>
      backend.json({
        app: { name: 'NexaBI', version: '0.9.0', environment: 'production' },
        database: { ok: true, dialect: 'postgresql', revision: '0013', latency_ms: 1 },
        storage: { ok: true },
        backup: { configured: true, last_backup_at: null, stale: true },
        accounts: { total: 2, admins: 1, active_sessions: 1 },
        exports_last_24h: { completed: 3 },
        ai: { enabled: false, requests_this_month: 0 },
        http: { requests: 10, server_error_rate: 0, mean_latency_ms: 12, uptime_seconds: 5 },
        security: { registration: 'closed', cookie_secure: true, trusted_proxy_hops: 1 },
      }),
    )
    route('GET', /^\/admin\/users$/, () => backend.json(users))
    route('GET', /^\/admin\/audit/, () =>
      backend.json([
        {
          id: 'a1',
          created_at: '2026-12-01T10:00:00Z',
          actor_name: null,
          action: 'auth.login',
          target_kind: null,
          target_id: null,
          outcome: 'denied',
          status_code: 401,
        },
      ]),
    )
    route('PATCH', /^\/admin\/users\/u2$/, () => backend.json({ ...users[1], is_active: false }))
    const user = userEvent.setup()
    wrap(<AdminPage />)
    const sys = await screen.findByTestId('system-overview')
    expect(within(sys).getByText('Healthy')).toBeInTheDocument()
    expect(within(sys).getByText('Out of date')).toBeInTheDocument()
    expect(await screen.findByText('auth.login')).toBeInTheDocument()
    expect(screen.getByText('Not signed in')).toBeInTheDocument()
    const row = (await screen.findByText('Vera')).closest('tr') as HTMLElement
    await user.click(within(row).getByRole('button', { name: 'Deactivate' }))
    expect(backend.bodies.find((b) => b.method === 'PATCH')?.body).toEqual({ is_active: false })
    // the administrator cannot deactivate themselves from the UI
    const own = (await screen.findByText(/Olivia \(you\)/)).closest('tr') as HTMLElement
    expect(within(own).getByRole('button', { name: 'Deactivate' })).toBeDisabled()
  })
})

describe('ChangePasswordCard', () => {
  it('sends both passwords to the API and confirms', async () => {
    route('POST', /^\/auth\/password$/, () => new Response(null, { status: 204 }))
    const user = userEvent.setup()
    wrap(<ChangePasswordCard />)
    await user.type(screen.getByLabelText('Current password'), 'old-password-1')
    await user.type(screen.getByLabelText('New password'), 'new-password-2')
    await user.click(screen.getByRole('button', { name: 'Change password' }))
    expect(await screen.findByText('Password changed.')).toBeInTheDocument()
    expect(backend.bodies.find((b) => b.path === '/auth/password')?.body).toEqual({
      current_password: 'old-password-1',
      new_password: 'new-password-2',
    })
  })
})
