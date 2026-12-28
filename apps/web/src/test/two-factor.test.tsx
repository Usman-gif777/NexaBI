import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { LoginPage } from '@/features/auth/login-page'
import { TwoFactorCard } from '@/features/auth/two-factor-card'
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

describe('Two-factor sign-in', () => {
  it('asks for the code only after the server says the password was right, then sends it', async () => {
    const bodies: unknown[] = []
    route('POST', /^\/auth\/login$/, (_m, b) => {
      bodies.push(b)
      const body = b as { mfa_code?: string }
      if (!body.mfa_code)
        return backend.json(
          {
            error: { code: 'mfa_required', message: 'Enter the code from your authenticator app.' },
          },
          401,
        )
      return backend.json({
        user: { id: 'u1', email: 'a@x.co', display_name: 'A', mfa_enabled: true },
        claimed_projects: 0,
        expires_at: '2030-01-01T00:00:00Z',
      })
    })
    const user = userEvent.setup()
    wrap(<LoginPage />)
    expect(screen.queryByLabelText('Authenticator code')).not.toBeInTheDocument()
    await user.type(screen.getByLabelText('Email'), 'a@x.co')
    await user.type(screen.getByLabelText('Password'), 'a long passphrase')
    await user.click(screen.getByRole('button', { name: 'Sign in' }))
    const field = await screen.findByLabelText('Authenticator code')
    expect(screen.queryByRole('alert')).not.toBeInTheDocument()
    await user.type(field, '123456')
    await user.click(screen.getByRole('button', { name: 'Sign in' }))
    await vi.waitFor(() => expect(bodies).toHaveLength(2))
    expect(bodies[1]).toEqual({
      email: 'a@x.co',
      password: 'a long passphrase',
      mfa_code: '123456',
    })
  })
})

describe('Two-factor card', () => {
  it('walks through setup and shows the recovery codes once', async () => {
    backend.me = { id: 'u1', email: 'a@x.co', display_name: 'A', is_admin: false }
    route('POST', /^\/auth\/mfa\/setup$/, () =>
      backend.json({ secret: 'JBSWY3DPEHPK3PXP', otpauth_uri: 'otpauth://totp/x' }),
    )
    let sent: unknown = null
    route('POST', /^\/auth\/mfa\/enable$/, (_m, b) => {
      sent = b
      return backend.json({ recovery_codes: ['aaaaaa-bbbbbb', 'cccccc-dddddd'] })
    })
    const user = userEvent.setup()
    wrap(<TwoFactorCard />)
    await user.click(await screen.findByRole('button', { name: 'Set up two-factor sign-in' }))
    expect(await screen.findByTestId('mfa-secret')).toHaveTextContent('JBSWY3DPEHPK3PXP')
    await user.type(screen.getByLabelText('6-digit code from the app'), '654321')
    await user.click(screen.getByRole('button', { name: 'Turn on' }))
    expect(await screen.findByTestId('recovery-codes')).toHaveTextContent('aaaaaa-bbbbbb')
    expect(sent).toEqual({ code: '654321' })
  })

  it('shows the server message for a wrong code', async () => {
    backend.me = { id: 'u1', email: 'a@x.co', display_name: 'A', is_admin: false }
    route('POST', /^\/auth\/mfa\/setup$/, () => backend.json({ secret: 'ABC', otpauth_uri: 'x' }))
    route('POST', /^\/auth\/mfa\/enable$/, () =>
      backend.json(
        { error: { code: 'unauthenticated', message: 'That code is not correct.' } },
        401,
      ),
    )
    const user = userEvent.setup()
    wrap(<TwoFactorCard />)
    await user.click(await screen.findByRole('button', { name: 'Set up two-factor sign-in' }))
    await user.type(await screen.findByLabelText('6-digit code from the app'), '000000')
    await user.click(screen.getByRole('button', { name: 'Turn on' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('That code is not correct.')
  })
})
