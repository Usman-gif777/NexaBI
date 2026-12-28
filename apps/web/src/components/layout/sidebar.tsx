import { NavLink } from 'react-router-dom'
import { PanelLeftClose, PanelLeftOpen, UserRound } from 'lucide-react'
import { useMe } from '@/features/auth/api'
import { cn } from '@/lib/utils'
import { useUiStore } from '@/lib/ui-store'
import { NAV_ITEMS, SETTINGS_ITEM, type NavItem } from '@/components/layout/nav-items'
import { LogoMark, Wordmark } from '@/components/layout/logo'

function SidebarLink({ item, collapsed }: { item: NavItem; collapsed: boolean }) {
  const Icon = item.icon
  return (
    <NavLink
      to={item.to}
      end={item.to === '/'}
      title={collapsed ? item.label : undefined}
      className={({ isActive }) =>
        cn(
          'flex items-center gap-3 rounded-md px-3 py-2 text-sm font-medium transition-colors',
          collapsed && 'justify-center px-0',
          isActive
            ? 'bg-sidebar-accent text-white'
            : 'text-sidebar-foreground/80 hover:bg-sidebar-accent/60 hover:text-white',
        )
      }
    >
      <Icon className="size-[18px] shrink-0" />
      {!collapsed && <span className="truncate">{item.label}</span>}
      {collapsed && <span className="sr-only">{item.label}</span>}
    </NavLink>
  )
}

export function Sidebar() {
  const collapsed = useUiStore((s) => s.sidebarCollapsed)
  const toggle = useUiStore((s) => s.toggleSidebar)
  const me = useMe().data

  return (
    <aside
      aria-label="Primary"
      className={cn(
        'flex h-screen shrink-0 flex-col border-r border-sidebar-border bg-sidebar text-sidebar-foreground transition-[width] duration-150',
        collapsed ? 'w-[68px]' : 'w-64',
      )}
    >
      <div
        className={cn(
          'flex h-16 items-center gap-3 border-b border-sidebar-border px-4',
          collapsed && 'justify-center px-0',
        )}
      >
        <LogoMark />
        {!collapsed && <Wordmark className="truncate text-white" />}
      </div>

      <nav className="flex-1 space-y-1 overflow-y-auto p-3" aria-label="Main navigation">
        {NAV_ITEMS.map((item) => (
          <SidebarLink key={item.to} item={item} collapsed={collapsed} />
        ))}
      </nav>

      <div className="space-y-1 border-t border-sidebar-border p-3">
        <SidebarLink item={SETTINGS_ITEM} collapsed={collapsed} />
        <button
          type="button"
          onClick={toggle}
          aria-label={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}
          className={cn(
            'flex w-full items-center gap-3 rounded-md px-3 py-2 text-sm text-sidebar-muted transition-colors hover:bg-sidebar-accent/60 hover:text-white',
            collapsed && 'justify-center px-0',
          )}
        >
          {collapsed ? (
            <PanelLeftOpen className="size-[18px]" />
          ) : (
            <>
              <PanelLeftClose className="size-[18px]" />
              <span>Collapse</span>
            </>
          )}
        </button>

        <div
          className={cn(
            'mt-2 flex items-center gap-3 rounded-md border border-sidebar-border px-3 py-2.5',
            collapsed && 'justify-center px-0',
          )}
        >
          <div className="flex size-8 shrink-0 items-center justify-center rounded-full bg-sidebar-accent">
            <UserRound className="size-4" />
          </div>
          {!collapsed && (
            <div className="min-w-0">
              <p className="truncate text-sm font-medium text-white">
                {me?.display_name ?? 'Signed in'}
              </p>
              <p className="truncate text-xs text-sidebar-muted">{me?.email}</p>
            </div>
          )}
        </div>
      </div>
    </aside>
  )
}
