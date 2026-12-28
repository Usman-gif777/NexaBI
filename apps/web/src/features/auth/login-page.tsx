import { useState, type FormEvent } from 'react'
import { FullLogo } from '@/components/layout/logo'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { ApiError } from '@/lib/api-client'
import { useAuthConfig, useLogin, usePasswordResetRequest, useRegister } from '@/features/auth/api'
import { API_BASE_URL, APP_NAME } from '@/lib/config'

/** Sign in / create account. Errors come from the API and never say which half of the pair was wrong. */
export function LoginPage() {
  const [mode, setMode] = useState<'login' | 'register'>('login')
  const [email, setEmail] = useState('')
  const [name, setName] = useState('')
  const [password, setPassword] = useState('')
  const [setupCode, setSetupCode] = useState('')
  const [mfaCode, setMfaCode] = useState('')
  const [forgot, setForgot] = useState(false)
  const resetRequest = usePasswordResetRequest()
  const config = useAuthConfig()
  // Unknown config (request failed) keeps the form usable; the server still enforces the rules.
  const registration = config.data?.registration ?? 'open'
  const canRegister = registration !== 'closed'
  const needsCode = Boolean(config.data?.setup_code_required)
  const login = useLogin()
  const register = useRegister()
  const active = mode === 'login' ? login : register
  // The server asks for the second step only after the password was right.
  const needsMfa = login.error instanceof ApiError && login.error.code === 'mfa_required'
  const mfaWanted = needsMfa || (mfaCode !== '' && login.isError)
  const error = needsMfa ? undefined : active.error?.message

  const submit = (e: FormEvent) => {
    e.preventDefault()
    if (mode === 'login')
      login.mutate({ email, password, ...(mfaCode.trim() ? { mfa_code: mfaCode.trim() } : {}) })
    else
      register.mutate({
        email,
        display_name: name,
        password,
        ...(needsCode ? { setup_code: setupCode } : {}),
      })
  }

  return (
    <main className="flex min-h-screen items-center justify-center bg-background px-4">
      <div className="w-full max-w-sm space-y-6 rounded-xl border bg-card p-6 shadow-card">
        <FullLogo />
        <h1 className="sr-only">{APP_NAME}</h1>
        <p className="text-sm text-muted-foreground">
          {mode === 'login' ? 'Sign in to your workspace.' : 'Create an account.'}
        </p>
        <form
          onSubmit={submit}
          className="space-y-4"
          aria-label={mode === 'login' ? 'Sign in' : 'Create account'}
        >
          {mode === 'register' && (
            <div className="space-y-1.5">
              <Label htmlFor="auth-name">Name</Label>
              <Input
                id="auth-name"
                value={name}
                onChange={(e) => setName(e.target.value)}
                required
                maxLength={120}
                autoComplete="name"
              />
            </div>
          )}
          <div className="space-y-1.5">
            <Label htmlFor="auth-email">Email</Label>
            <Input
              id="auth-email"
              type="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              required
              autoComplete="email"
            />
          </div>
          <div className="space-y-1.5">
            <Label htmlFor="auth-password">Password</Label>
            <Input
              id="auth-password"
              type="password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              required
              minLength={mode === 'register' ? 8 : 1}
              autoComplete={mode === 'login' ? 'current-password' : 'new-password'}
            />
            {mode === 'register' && (
              <p className="text-xs text-muted-foreground">At least 8 characters.</p>
            )}
          </div>
          {mode === 'login' && mfaWanted && (
            <div className="space-y-1.5">
              <Label htmlFor="auth-mfa">Authenticator code</Label>
              <Input
                id="auth-mfa"
                value={mfaCode}
                onChange={(e) => setMfaCode(e.target.value)}
                required
                autoFocus
                autoComplete="one-time-code"
                inputMode="text"
                maxLength={32}
              />
              <p className="text-xs text-muted-foreground">
                Enter the 6-digit code from your authenticator app, or one of your recovery codes.
              </p>
            </div>
          )}
          {mode === 'register' && needsCode && (
            <div className="space-y-1.5">
              <Label htmlFor="auth-setup-code">Setup code</Label>
              <Input
                id="auth-setup-code"
                type="password"
                value={setupCode}
                onChange={(e) => setSetupCode(e.target.value)}
                required
                autoComplete="off"
              />
              <p className="text-xs text-muted-foreground">
                The first account needs the setup code from the server configuration.
              </p>
            </div>
          )}
          {error && (
            <p role="alert" className="text-sm text-destructive">
              {error}
            </p>
          )}
          <Button type="submit" className="w-full" disabled={active.isPending}>
            {active.isPending ? 'Please wait…' : mode === 'login' ? 'Sign in' : 'Create account'}
          </Button>
        </form>
        {mode === 'login' && config.data?.sso_enabled && (
          <div className="space-y-2">
            <Button asChild variant="outline" className="w-full">
              <a href={`${API_BASE_URL}/auth/oidc/login`}>
                Sign in with {config.data.sso_label ?? 'single sign-on'}
              </a>
            </Button>
          </div>
        )}
        {mode === 'login' && new URLSearchParams(window.location.search).has('sso_error') && (
          <p role="alert" className="text-sm text-destructive">
            Single sign-on did not work. Try again, or ask an administrator if you have an account.
          </p>
        )}
        {mode === 'login' && config.data?.password_reset_available && (
          <div className="space-y-2">
            {!forgot ? (
              <button
                type="button"
                className="text-sm text-primary underline-offset-4 hover:underline"
                onClick={() => setForgot(true)}
              >
                Forgot your password?
              </button>
            ) : resetRequest.isSuccess ? (
              <p role="status" className="text-sm">
                If that address has an account, a reset link has been sent.
              </p>
            ) : (
              <div className="space-y-2">
                <p className="text-xs text-muted-foreground">
                  We will e-mail a reset link to the address typed above.
                </p>
                <Button
                  type="button"
                  variant="outline"
                  className="w-full"
                  disabled={!email || resetRequest.isPending}
                  onClick={() => resetRequest.mutate(email)}
                >
                  Send reset link
                </Button>
                {resetRequest.isError && (
                  <p role="alert" className="text-sm text-destructive">
                    {resetRequest.error.message}
                  </p>
                )}
              </div>
            )}
          </div>
        )}
        {canRegister || mode === 'register' ? (
          <button
            type="button"
            className="text-sm text-primary underline-offset-4 hover:underline"
            onClick={() => {
              login.reset()
              register.reset()
              setMode(mode === 'login' ? 'register' : 'login')
            }}
          >
            {mode === 'login' ? 'Need an account? Create one' : 'Have an account? Sign in'}
          </button>
        ) : (
          <p className="text-sm text-muted-foreground">
            New accounts are created by an administrator.
          </p>
        )}
      </div>
    </main>
  )
}
