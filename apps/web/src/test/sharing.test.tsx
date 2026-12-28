import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { AuthGate } from '@/features/auth/auth-gate'
import { ShareDialog } from '@/features/sharing/share-dialog'
import { PublicViewer } from '@/features/sharing/public-viewer'
import { FakeBackend } from '@/test/fake-backend'

let backend: FakeBackend
beforeEach(() => {
  backend = new FakeBackend()
  backend.install()
})
afterEach(() => vi.unstubAllGlobals())

const client = () => new QueryClient({ defaultOptions: { queries: { retry: false } } })
const route = (
  method: string,
  pattern: RegExp,
  handle: (m: RegExpMatchArray, b: unknown) => Response,
) => backend.routes.push({ method, pattern, handle })

describe('AuthGate', () => {
  function app() {
    render(
      <QueryClientProvider client={client()}>
        <MemoryRouter>
          <Routes>
            <Route element={<AuthGate />}>
              <Route index element={<p>Workspace home</p>} />
            </Route>
          </Routes>
        </MemoryRouter>
      </QueryClientProvider>,
    )
  }

  it('shows the app when a session exists', async () => {
    app()
    expect(await screen.findByText('Workspace home')).toBeInTheDocument()
  })

  it('shows the sign-in form without a session and signs in through the API', async () => {
    backend.me = null
    route('POST', /^\/auth\/login$/, () => {
      backend.me = { id: 'u-2', email: 'a@b.co', display_name: 'Ada' }
      return backend.json({
        user: backend.me,
        claimed_projects: 0,
        expires_at: '2027-01-01T00:00:00Z',
      })
    })
    const user = userEvent.setup()
    app()
    expect(await screen.findByRole('form', { name: 'Sign in' })).toBeInTheDocument()
    expect(screen.queryByText('Workspace home')).not.toBeInTheDocument()
    await user.type(screen.getByLabelText('Email'), 'a@b.co')
    await user.type(screen.getByLabelText('Password'), 'correct-horse')
    await user.click(screen.getByRole('button', { name: 'Sign in' }))
    expect(await screen.findByText('Workspace home')).toBeInTheDocument()
    expect(backend.bodies.find((b) => b.path === '/auth/login')?.body).toEqual({
      email: 'a@b.co',
      password: 'correct-horse',
    })
  })

  it('hides account creation when the server has registration closed', async () => {
    backend.me = null
    route('GET', /^\/auth\/config$/, () =>
      backend.json({ registration: 'closed', setup_code_required: false, first_account: false }),
    )
    app()
    expect(await screen.findByText(/created by an administrator/i)).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /Create one/ })).not.toBeInTheDocument()
  })

  it('asks for the setup code on first-account setup and sends it', async () => {
    backend.me = null
    route('GET', /^\/auth\/config$/, () =>
      backend.json({ registration: 'setup', setup_code_required: true, first_account: true }),
    )
    route('POST', /^\/auth\/register$/, () => {
      backend.me = { id: 'u-1', email: 'o@b.co', display_name: 'Olivia', is_admin: true }
      return backend.json(
        { user: backend.me, claimed_projects: 0, expires_at: '2027-01-01T00:00:00Z' },
        201,
      )
    })
    const user = userEvent.setup()
    app()
    await user.click(await screen.findByRole('button', { name: /Create one/ }))
    await user.type(await screen.findByLabelText('Setup code'), 'the-code')
    await user.type(screen.getByLabelText('Name'), 'Olivia')
    await user.type(screen.getByLabelText('Email'), 'o@b.co')
    await user.type(screen.getByLabelText('Password'), 'long-enough-pw')
    await user.click(screen.getByRole('button', { name: 'Create account' }))
    expect(await screen.findByText('Workspace home')).toBeInTheDocument()
    expect(backend.bodies.find((b) => b.path === '/auth/register')?.body).toMatchObject({
      setup_code: 'the-code',
    })
  })

  it('shows the server message for bad credentials and stays signed out', async () => {
    backend.me = null
    route('POST', /^\/auth\/login$/, () =>
      backend.json(
        { error: { code: 'invalid_credentials', message: 'Email or password is incorrect.' } },
        401,
      ),
    )
    const user = userEvent.setup()
    app()
    await user.type(await screen.findByLabelText('Email'), 'a@b.co')
    await user.type(screen.getByLabelText('Password'), 'nope')
    await user.click(screen.getByRole('button', { name: 'Sign in' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('Email or password is incorrect.')
    expect(screen.queryByText('Workspace home')).not.toBeInTheDocument()
  })
})

const shares = (over: object = {}) => ({
  owner_name: 'Olivia Owner',
  users: [],
  links: [],
  ...over,
})

describe('ShareDialog', () => {
  it('searches existing users and shares with the chosen role', async () => {
    let state = shares()
    route('GET', /^\/dashboards\/d1\/shares$/, () => backend.json(state))
    route('GET', /^\/dashboards\/d1\/shares\/candidates/, () =>
      backend.json([
        {
          id: 'u-9',
          email_hint: 'v***@example.com',
          display_name: 'Vera Viewer',
          has_access: false,
        },
      ]),
    )
    route('POST', /^\/dashboards\/d1\/shares\/users$/, (_m, b) => {
      const body = b as { user_id: string; role: 'viewer' | 'editor' }
      state = shares({
        users: [
          {
            user_id: body.user_id,
            email: 'vera@example.com',
            display_name: 'Vera Viewer',
            role: body.role,
            shared_by_name: 'Olivia Owner',
            created_at: '2026-12-01T10:00:00Z',
            updated_at: '2026-12-01T10:00:00Z',
          },
        ],
      })
      return backend.json(state.users[0], 201)
    })
    const user = userEvent.setup()
    render(
      <QueryClientProvider client={client()}>
        <ShareDialog dashboardId="d1" dashboardName="Sales" onClose={() => {}} />
      </QueryClientProvider>,
    )
    await user.selectOptions(screen.getByLabelText('Role for new person'), 'editor')
    await user.type(screen.getByLabelText('Add a person'), 'ver')
    expect(await screen.findByText('v***@example.com')).toBeInTheDocument()
    await user.click(await screen.findByRole('button', { name: 'Share with Vera Viewer' }))
    const list = await screen.findByRole('list', { name: 'People with access' })
    expect(await within(list).findByText(/Shared by Olivia Owner/)).toBeInTheDocument()
    expect(screen.getByLabelText('Role for Vera Viewer')).toHaveValue('editor')
    expect(backend.bodies.find((b) => b.path === '/dashboards/d1/shares/users')?.body).toEqual({
      user_id: 'u-9',
      role: 'editor',
    })
  })

  it('does not search before three characters and never calls a global user search', async () => {
    route('GET', /^\/dashboards\/d1\/shares$/, () => backend.json(shares()))
    const user = userEvent.setup()
    render(
      <QueryClientProvider client={client()}>
        <ShareDialog dashboardId="d1" dashboardName="Sales" onClose={() => {}} />
      </QueryClientProvider>,
    )
    let searched = false
    route('GET', /^\/dashboards\/d1\/shares\/candidates/, () => {
      searched = true
      return backend.json([])
    })
    await user.type(screen.getByLabelText('Add a person'), 've')
    expect(screen.queryByRole('list', { name: 'Search results' })).not.toBeInTheDocument()
    expect(searched).toBe(false)
  })

  it('tells the owner when nobody matches (existing users only)', async () => {
    route('GET', /^\/dashboards\/d1\/shares$/, () => backend.json(shares()))
    route('GET', /^\/dashboards\/d1\/shares\/candidates/, () => backend.json([]))
    const user = userEvent.setup()
    render(
      <QueryClientProvider client={client()}>
        <ShareDialog dashboardId="d1" dashboardName="Sales" onClose={() => {}} />
      </QueryClientProvider>,
    )
    await user.type(screen.getByLabelText('Add a person'), 'zzz')
    expect(await screen.findByText(/No existing user matches/)).toBeInTheDocument()
  })

  it('creates a link, really copies it, and never shows the raw token again', async () => {
    const TOKEN = 'tok_raw_secret_value_123'
    let links: object[] = []
    route('GET', /^\/dashboards\/d1\/shares$/, () => backend.json(shares({ links })))
    route('POST', /^\/dashboards\/d1\/shares\/links$/, () => {
      const l = {
        id: 'l1',
        status: 'active',
        enabled: true,
        has_password: false,
        expires_at: null,
        created_at: '2026-12-01T10:00:00Z',
        created_by_name: 'Olivia Owner',
        last_accessed_at: null,
        access_count: 0,
      }
      links = [l]
      return backend.json({ ...l, token: TOKEN }, 201)
    })
    const user = userEvent.setup() // installs its own clipboard, so ours goes in afterwards
    const writeText = vi.fn().mockResolvedValue(undefined)
    Object.defineProperty(navigator, 'clipboard', { value: { writeText }, configurable: true })
    const mount = () =>
      render(
        <QueryClientProvider client={client()}>
          <ShareDialog dashboardId="d1" dashboardName="Sales" onClose={() => {}} />
        </QueryClientProvider>,
      )
    const first = mount()
    await user.click(screen.getByRole('tab', { name: 'Public link' }))
    await user.click(await screen.findByRole('button', { name: 'Create public link' }))
    const field = await screen.findByLabelText('Public link')
    expect((field as HTMLInputElement).value).toBe(`${window.location.origin}/shared/${TOKEN}`)
    await user.click(screen.getByRole('button', { name: 'Copy link' }))
    await waitFor(() =>
      expect(writeText).toHaveBeenCalledWith(`${window.location.origin}/shared/${TOKEN}`),
    )
    expect(await screen.findByRole('button', { name: 'Copied' })).toBeInTheDocument()
    first.unmount()

    // Reopen: the link is listed, but its address is gone for good.
    mount()
    await user.click(screen.getByRole('tab', { name: 'Public link' }))
    expect(await screen.findByText('Active')).toBeInTheDocument()
    expect(screen.queryByLabelText('Public link')).not.toBeInTheDocument()
    expect(document.body.textContent).not.toContain(TOKEN)
  })

  it('reports a blocked clipboard instead of pretending it copied', async () => {
    let links: object[] = []
    route('GET', /^\/dashboards\/d1\/shares$/, () => backend.json(shares({ links })))
    route('POST', /^\/dashboards\/d1\/shares\/links$/, () => {
      const l = {
        id: 'l1',
        status: 'active',
        enabled: true,
        has_password: false,
        expires_at: null,
        created_at: '2026-12-01T10:00:00Z',
        created_by_name: 'Olivia Owner',
        last_accessed_at: null,
        access_count: 0,
      }
      links = [l]
      return backend.json({ ...l, token: 'abc' }, 201)
    })
    const user = userEvent.setup()
    Object.defineProperty(navigator, 'clipboard', {
      value: { writeText: vi.fn().mockRejectedValue(new Error('denied')) },
      configurable: true,
    })
    render(
      <QueryClientProvider client={client()}>
        <ShareDialog dashboardId="d1" dashboardName="Sales" onClose={() => {}} />
      </QueryClientProvider>,
    )
    await user.click(screen.getByRole('tab', { name: 'Public link' }))
    await user.click(await screen.findByRole('button', { name: 'Create public link' }))
    await user.click(await screen.findByRole('button', { name: 'Copy link' }))
    expect(await screen.findByRole('alert')).toHaveTextContent(/blocked copying/i)
    expect(screen.queryByRole('button', { name: 'Copied' })).not.toBeInTheDocument()
  })
})

describe('PublicViewer', () => {
  const view = () =>
    render(
      <QueryClientProvider client={client()}>
        <PublicViewer token="tok" />
      </QueryClientProvider>,
    )
  const err = (status: number, code: string) =>
    backend.json({ error: { code, message: code } }, status)

  it.each([
    ['link_invalid', 404, 'This link is not valid'],
    ['link_revoked', 410, 'This link has been revoked'],
    ['link_expired', 410, 'This link has expired'],
    ['link_disabled', 410, 'This link is paused'],
  ])('explains %s without exposing anything else', async (code, status, text) => {
    route('GET', /^\/public\/dashboards\/tok$/, () => err(status, code))
    view()
    expect(await screen.findByText(text)).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /edit|share|publish/i })).not.toBeInTheDocument()
  })

  it('asks for the password, sends it only as a header, and opens when correct', async () => {
    const seen: (string | null)[] = []
    route('GET', /^\/public\/dashboards\/tok$/, () => {
      const pw = backend.lastHeaders['x-share-password'] ?? null
      seen.push(pw)
      if (!pw) return err(401, 'link_password_required')
      if (pw !== 'right-pass') return err(401, 'link_password_invalid')
      return backend.json({
        name: 'Quarterly Board',
        description: '',
        last_refreshed_at: null,
        pages: [{ id: 'p1', name: 'Overview', description: '', position: 0, widgets: [] }],
        filters: [],
        link_expires_at: null,
        read_only: true,
      })
    })
    route('POST', /^\/public\/dashboards\/tok\/results$/, () =>
      backend.json({
        page_id: 'p1',
        widgets: [],
        warnings: [],
        calculated_at: '2026-12-01T00:00:00Z',
      }),
    )
    const user = userEvent.setup()
    view()
    await user.type(await screen.findByLabelText('Password', { selector: 'input' }), 'wrong')
    await user.click(screen.getByRole('button', { name: 'Open dashboard' }))
    expect(await screen.findByText('That password is not correct.')).toBeInTheDocument()
    await user.clear(screen.getByLabelText('Password', { selector: 'input' }))
    await user.type(screen.getByLabelText('Password', { selector: 'input' }), 'right-pass')
    await user.click(screen.getByRole('button', { name: 'Open dashboard' }))
    expect(await screen.findByRole('heading', { name: 'Quarterly Board' })).toBeInTheDocument()
    expect(screen.getByText('Read-only')).toBeInTheDocument()
    expect(
      screen.queryByRole('button', { name: /edit|share|publish|refresh|export/i }),
    ).not.toBeInTheDocument()
    expect(seen).toEqual([null, 'wrong', 'right-pass'])
  })
})
