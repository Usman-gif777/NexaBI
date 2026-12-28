import { useState, type FormEvent } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { BarChart3 } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { usePasswordResetConfirm } from '@/features/auth/api'
import { APP_NAME } from '@/lib/config'

/** Opened from the e-mailed link: /reset-password?token=... The server checks the one-time token. */
export function ResetPasswordPage() {
  const [params] = useSearchParams()
  const token = params.get('token') ?? ''
  const [pw, setPw] = useState('')
  const confirm = usePasswordResetConfirm()

  const submit = (e: FormEvent) => {
    e.preventDefault()
    confirm.mutate({ token, new_password: pw })
  }

  return (
    <main className="flex min-h-screen items-center justify-center bg-background px-4">
      <div className="w-full max-w-sm space-y-6 rounded-xl border bg-card p-6 shadow-card">
        <div className="flex items-center gap-2">
          <BarChart3 className="size-6 text-primary" />
          <h1 className="text-xl font-semibold">{APP_NAME}</h1>
        </div>
        {confirm.isSuccess ? (
          <div className="space-y-3">
            <p role="status" className="text-sm">
              Your password was changed. You were signed out everywhere.
            </p>
            <Link className="text-sm text-primary underline-offset-4 hover:underline" to="/">
              Go to sign in
            </Link>
          </div>
        ) : (
          <form onSubmit={submit} className="space-y-4" aria-label="Choose a new password">
            <p className="text-sm text-muted-foreground">Choose a new password.</p>
            {!token && (
              <p role="alert" className="text-sm text-destructive">
                This link is incomplete. Open the link from the e-mail again.
              </p>
            )}
            <div className="space-y-1.5">
              <Label htmlFor="reset-pw">New password</Label>
              <Input
                id="reset-pw"
                type="password"
                value={pw}
                onChange={(e) => setPw(e.target.value)}
                minLength={8}
                required
                autoComplete="new-password"
              />
              <p className="text-xs text-muted-foreground">At least 8 characters.</p>
            </div>
            {confirm.isError && (
              <p role="alert" className="text-sm text-destructive">
                {confirm.error.message}
              </p>
            )}
            <Button type="submit" className="w-full" disabled={!token || confirm.isPending}>
              {confirm.isPending ? 'Please wait…' : 'Change password'}
            </Button>
          </form>
        )}
      </div>
    </main>
  )
}
