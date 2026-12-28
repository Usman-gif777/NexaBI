import { Link, useLocation } from 'react-router-dom'
import { Bell, LogOut, Search, Settings, ShieldCheck, UserRound, KeyRound } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu'
import { useLogout, useMe } from '@/features/auth/api'
import { APP_NAME } from '@/lib/config'
import { titleForPath } from '@/components/layout/nav-items'
import { ThemeSwitcher } from '@/components/layout/theme-switcher'

export function Topbar() {
  const { pathname } = useLocation()
  const title = titleForPath(pathname)
  const me = useMe().data
  const logout = useLogout()

  return (
    <header className="flex h-16 shrink-0 items-center gap-4 border-b bg-card px-6">
      <nav aria-label="Breadcrumb" className="flex min-w-0 items-center gap-2 text-sm">
        <span className="hidden text-muted-foreground sm:inline">{APP_NAME}</span>
        <span className="hidden text-muted-foreground sm:inline">/</span>
        <span className="truncate font-semibold">{title}</span>
      </nav>

      <div className="relative ml-auto hidden max-w-xs flex-1 md:block">
        <Search className="absolute top-2.5 left-3 size-4 text-muted-foreground" />
        <Input
          disabled
          placeholder="Global search (coming later)"
          aria-label="Global search, not yet available"
          className="pl-9"
        />
      </div>

      <div className="ml-auto flex items-center gap-1 md:ml-0">
        <Button
          variant="ghost"
          size="icon"
          disabled
          aria-label="Notifications, not yet available"
          title="Notifications are not available yet"
        >
          <Bell />
        </Button>
        <ThemeSwitcher />
        <DropdownMenu>
          <DropdownMenuTrigger asChild>
            <Button variant="ghost" size="icon" aria-label="Open profile menu">
              <span className="flex size-7 items-center justify-center rounded-full bg-secondary">
                <UserRound className="size-4" />
              </span>
            </Button>
          </DropdownMenuTrigger>
          <DropdownMenuContent align="end">
            <DropdownMenuLabel>
              {me?.display_name ?? 'Signed in'}
              <span className="block text-xs font-normal text-muted-foreground">{me?.email}</span>
            </DropdownMenuLabel>
            <DropdownMenuSeparator />
            <DropdownMenuItem asChild>
              <Link to="/settings">
                <Settings />
                Settings
              </Link>
            </DropdownMenuItem>
            <DropdownMenuItem asChild>
              <Link to="/account">
                <KeyRound />
                Account and password
              </Link>
            </DropdownMenuItem>
            {me?.is_admin && (
              <DropdownMenuItem asChild>
                <Link to="/admin">
                  <ShieldCheck />
                  Administration
                </Link>
              </DropdownMenuItem>
            )}
            <DropdownMenuItem onSelect={() => logout.mutate()}>
              <LogOut />
              Sign out
            </DropdownMenuItem>
          </DropdownMenuContent>
        </DropdownMenu>
      </div>
    </header>
  )
}
