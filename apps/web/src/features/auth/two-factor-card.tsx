import { useState, type FormEvent } from 'react'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { useMe, useMfaDisable, useMfaEnable, useMfaSetup } from '@/features/auth/api'

/** Two-factor sign-in with an authenticator app (TOTP). The server decides everything; this only collects codes. */
export function TwoFactorCard() {
  const me = useMe()
  const setup = useMfaSetup()
  const enable = useMfaEnable()
  const disable = useMfaDisable()
  const [code, setCode] = useState('')
  const [password, setPassword] = useState('')
  const [offDone, setOffDone] = useState(false)
  const on = Boolean(me.data?.mfa_enabled)
  const codes = enable.data?.recovery_codes

  function confirm(e: FormEvent) {
    e.preventDefault()
    enable.mutate(code.trim(), { onSuccess: () => setCode('') })
  }
  function turnOff(e: FormEvent) {
    e.preventDefault()
    disable.mutate(
      { password, code: code.trim() },
      {
        onSuccess: () => {
          setPassword('')
          setCode('')
          setOffDone(true)
          setup.reset()
          enable.reset()
        },
      },
    )
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle>Two-factor sign-in</CardTitle>
        <CardDescription>
          {on
            ? 'On: signing in needs a code from your authenticator app.'
            : 'Add a second step at sign-in with an authenticator app (Microsoft Authenticator, Google Authenticator, Authy…).'}
        </CardDescription>
      </CardHeader>
      <CardContent className="space-y-4">
        {codes && (
          <div role="status" className="space-y-2 rounded-md border p-3 text-sm">
            <p className="font-medium">Save these recovery codes now. They are shown only once.</p>
            <p className="text-muted-foreground">
              Each works one time if you lose your phone. Keep them somewhere safe.
            </p>
            <ul className="grid grid-cols-2 gap-1 font-mono" data-testid="recovery-codes">
              {codes.map((c) => (
                <li key={c}>{c}</li>
              ))}
            </ul>
          </div>
        )}
        {offDone && !on && (
          <p role="status" className="text-sm">
            Two-factor sign-in is off.
          </p>
        )}
        {!on && !setup.data && (
          <Button onClick={() => setup.mutate()} disabled={setup.isPending}>
            Set up two-factor sign-in
          </Button>
        )}
        {!on && setup.data && (
          <form onSubmit={confirm} className="space-y-3" aria-label="Confirm two-factor setup">
            <p className="text-sm">
              In your authenticator app choose “Enter a setup key” and type this key (account:{' '}
              {me.data?.email}):
            </p>
            <p
              className="rounded bg-muted p-2 font-mono text-sm break-all"
              data-testid="mfa-secret"
            >
              {setup.data.secret}
            </p>
            <div className="grid gap-1">
              <Label htmlFor="mfa-confirm">6-digit code from the app</Label>
              <Input
                id="mfa-confirm"
                value={code}
                onChange={(e) => setCode(e.target.value)}
                inputMode="numeric"
                autoComplete="one-time-code"
                maxLength={8}
                required
              />
            </div>
            <Button type="submit" disabled={enable.isPending}>
              Turn on
            </Button>
          </form>
        )}
        {on && (
          <form onSubmit={turnOff} className="space-y-3" aria-label="Turn off two-factor">
            <div className="grid gap-1">
              <Label htmlFor="mfa-off-pw">Password</Label>
              <Input
                id="mfa-off-pw"
                type="password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                autoComplete="current-password"
                required
              />
            </div>
            <div className="grid gap-1">
              <Label htmlFor="mfa-off-code">Authenticator or recovery code</Label>
              <Input
                id="mfa-off-code"
                value={code}
                onChange={(e) => setCode(e.target.value)}
                maxLength={32}
                required
              />
            </div>
            <Button type="submit" variant="outline" disabled={disable.isPending}>
              Turn off two-factor
            </Button>
          </form>
        )}
        {(setup.error ?? enable.error ?? disable.error) && (
          <p role="alert" className="text-sm text-destructive">
            {(setup.error ?? enable.error ?? disable.error)?.message}
          </p>
        )}
      </CardContent>
    </Card>
  )
}
