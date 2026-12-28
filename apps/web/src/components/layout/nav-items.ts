import {
  BarChart3,
  Database,
  FileDown,
  FolderKanban,
  Home,
  LayoutTemplate,
  type LucideIcon,
  Settings,
  Sparkles,
} from 'lucide-react'

export interface NavItem {
  to: string
  label: string
  title: string
  icon: LucideIcon
}

export const NAV_ITEMS: NavItem[] = [
  { to: '/', label: 'Home', title: 'Home', icon: Home },
  { to: '/projects', label: 'My Projects', title: 'My Projects', icon: FolderKanban },
  { to: '/data-sources', label: 'Data Sources', title: 'Data Sources', icon: Database },
  { to: '/dashboards', label: 'My Dashboards', title: 'My Dashboards', icon: BarChart3 },
  { to: '/templates', label: 'Templates', title: 'Templates', icon: LayoutTemplate },
  { to: '/ai-builder', label: 'AI Builder', title: 'AI Dashboard Builder', icon: Sparkles },
  { to: '/exports', label: 'Exports', title: 'Exports & Reports', icon: FileDown },
]

export const SETTINGS_ITEM: NavItem = {
  to: '/settings',
  label: 'Settings',
  title: 'Settings',
  icon: Settings,
}

export function titleForPath(pathname: string): string {
  const all = [...NAV_ITEMS, SETTINGS_ITEM]
  const match = all
    .filter((item) => (item.to === '/' ? pathname === '/' : pathname.startsWith(item.to)))
    .sort((a, b) => b.to.length - a.to.length)[0]
  return match?.title ?? 'NexaBI'
}
