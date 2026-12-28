import { Outlet } from 'react-router-dom'
import { Sidebar } from '@/components/layout/sidebar'
import { KeyboardShortcuts } from '@/components/layout/keyboard-shortcuts'
import { Topbar } from '@/components/layout/topbar'

export function AppLayout() {
  return (
    <div className="flex h-screen overflow-hidden">
      <KeyboardShortcuts />
      <Sidebar />
      <div className="flex min-w-0 flex-1 flex-col">
        <Topbar />
        <main className="min-w-0 flex-1 overflow-y-auto">
          <div className="mx-auto w-full max-w-7xl space-y-8 p-6 lg:p-8">
            <Outlet />
          </div>
        </main>
      </div>
    </div>
  )
}
