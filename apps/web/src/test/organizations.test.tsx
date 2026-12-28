import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { OrganizationsCard } from '@/features/organizations/organizations-card'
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

describe('Organizations card', () => {
  it('creates an organization with a first administrator and lists it', async () => {
    let orgs: unknown[] = []
    let created: unknown = null
    route('GET', /^\/admin\/users$/, () => backend.json(users))
    route('GET', /^\/admin\/organizations$/, () => backend.json(orgs))
    route('POST', /^\/admin\/organizations$/, (_m, b) => {
      created = b
      orgs = [{ id: 'o1', name: 'Acme', role: null, members: 1, projects: 0 }]
      return backend.json(orgs[0], 201)
    })
    route('GET', /^\/organizations\/o1\/members$/, () =>
      backend.json([{ user_id: 'u2', display_name: 'Vera', email: 'v@x.co', role: 'admin' }]),
    )
    const user = userEvent.setup()
    wrap(<OrganizationsCard />)
    expect(await screen.findByText('No organizations yet.')).toBeInTheDocument()
    await user.type(screen.getByLabelText('Organization name'), 'Acme')
    await user.selectOptions(await screen.findByLabelText(/First administrator/), 'u2')
    await user.click(screen.getByRole('button', { name: 'Create organization' }))
    expect(await screen.findByText(/1 members · 0 projects/)).toBeInTheDocument()
    expect(created).toEqual({ name: 'Acme', first_admin_user_id: 'u2' })
    // the new organization opens its member list
    expect(await screen.findByLabelText('Role of Vera')).toHaveValue('admin')
  })

  it('shows the plain server message when a member cannot be removed', async () => {
    route('GET', /^\/admin\/users$/, () => backend.json(users))
    route('GET', /^\/admin\/organizations$/, () =>
      backend.json([{ id: 'o1', name: 'Acme', role: null, members: 1, projects: 0 }]),
    )
    route('GET', /^\/organizations\/o1\/members$/, () =>
      backend.json([{ user_id: 'u2', display_name: 'Vera', email: 'v@x.co', role: 'admin' }]),
    )
    route('DELETE', /^\/organizations\/o1\/members\/u2$/, () =>
      backend.json(
        {
          error: {
            code: 'last_admin',
            message: 'An organization must keep at least one administrator.',
          },
        },
        409,
      ),
    )
    const user = userEvent.setup()
    wrap(<OrganizationsCard />)
    await user.click(await screen.findByRole('button', { name: 'Manage members' }))
    await user.click(await screen.findByRole('button', { name: 'Remove' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('at least one administrator')
  })
})
