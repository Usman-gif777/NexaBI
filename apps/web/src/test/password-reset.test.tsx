import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { LoginPage } from '@/features/auth/login-page'
import { ResetPasswordPage } from '@/features/auth/reset-password-page'
import { FakeBackend } from '@/test/fake-backend'

let backend: FakeBackend
beforeEach(() => {
  backend = new FakeBackend()
  backend.install()
})
afterEach(() => vi.unstubAllGlobals())
const wrap = (ui: React.ReactNode, at = '/') =>
  render(
    <QueryClientProvider
      client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}
    >
      <MemoryRouter initialEntries={[at]}>{ui}</MemoryRouter>
    </QueryClientProvider>,
  )
const route = (m: string, p: RegExp, h: (x: RegExpMatchArray, b: unknown) => Response) =>
  backend.routes.push({ method: m, pattern: p, handle: h })

describe('Password reset by e-mail', () => {
  it('offers "Forgot your password?" only when the server has e-mail configured', async () => {
    route('GET', /^\/auth\/config$/, () =>
      backend.json({ registration: 'closed', setup_code_required: false, first_account: false }),
    )
    wrap(<LoginPage />)
    await screen.findByText('New accounts are created by an administrator.')
    expect(screen.queryByText('Forgot your password?')).not.toBeInTheDocument()
  })

  it('requests a link for the typed address', async () => {
    let sent: unknown = null
    route('GET', /^\/auth\/config$/, () =>
      backend.json({
        registration: 'closed',
        setup_code_required: false,
        first_account: false,
        password_reset_available: true,
      }),
    )
    route('POST', /^\/auth\/password-reset\/request$/, (_m, b) => {
      sent = b
      return backend.json({ status: 'ok' }, 202)
    })
    const user = userEvent.setup()
    wrap(<LoginPage />)
    await user.type(screen.getByLabelText('Email'), 'a@x.co')
    await user.click(await screen.findByText('Forgot your password?'))
    await user.click(screen.getByRole('button', { name: 'Send reset link' }))
    expect(await screen.findByRole('status')).toHaveTextContent('reset link has been sent')
    expect(sent).toEqual({ email: 'a@x.co' })
  })

  it('sets the new password with the token from the link and shows server errors', async () => {
    const bodies: unknown[] = []
    route('POST', /^\/auth\/password-reset\/confirm$/, (_m, b) => {
      bodies.push(b)
      return bodies.length === 1
        ? backend.json(
            {
              error: { code: 'unauthenticated', message: 'This reset link is not valid any more.' },
            },
            401,
          )
        : new Response(null, { status: 204 })
    })
    const user = userEvent.setup()
    wrap(<ResetPasswordPage />, '/reset-password?token=abc123abc123abc123abc123')
    await user.type(screen.getByLabelText('New password'), 'a brand new passphrase')
    await user.click(screen.getByRole('button', { name: 'Change password' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('not valid any more')
    await user.click(screen.getByRole('button', { name: 'Change password' }))
    expect(await screen.findByRole('status')).toHaveTextContent('Your password was changed')
    expect(bodies[1]).toEqual({
      token: 'abc123abc123abc123abc123',
      new_password: 'a brand new passphrase',
    })
  })
})

describe('Single sign-on button', () => {
  it('appears only when the server has it configured and links to the server login route', async () => {
    route('GET', /^\/auth\/config$/, () =>
      backend.json({
        registration: 'closed',
        setup_code_required: false,
        first_account: false,
        sso_enabled: true,
        sso_label: 'Contoso',
      }),
    )
    wrap(<LoginPage />)
    const link = await screen.findByRole('link', { name: 'Sign in with Contoso' })
    expect(link.getAttribute('href')).toMatch(/\/auth\/oidc\/login$/)
  })

  it('has no SSO button by default', async () => {
    route('GET', /^\/auth\/config$/, () =>
      backend.json({ registration: 'closed', setup_code_required: false, first_account: false }),
    )
    wrap(<LoginPage />)
    await screen.findByText('New accounts are created by an administrator.')
    expect(screen.queryByRole('link', { name: /Sign in with/ })).not.toBeInTheDocument()
  })
})
