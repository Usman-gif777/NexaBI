import { ResetPasswordPage } from '@/features/auth/reset-password-page'
import { lazy, Suspense, useEffect, useState } from 'react'
import { QueryClientProvider } from '@tanstack/react-query'
import { BrowserRouter, Route, Routes } from 'react-router-dom'
import { Toaster } from '@/components/common/toaster'
import { AuthGate } from '@/features/auth/auth-gate'
import { AppLayout } from '@/components/layout/app-layout'
import { createQueryClient } from '@/lib/query-client'
import { applyTheme, useThemeStore, watchSystemTheme } from '@/lib/theme-store'
import { AiBuilderPage } from '@/pages/ai-builder-page'
import { CalculationWorkspacePage } from '@/pages/calculation-workspace-page'
import { DashboardsPage } from '@/pages/dashboards-page'
import { DataSourceExplorerPage } from '@/pages/data-source-explorer-page'
import { DataSourcesPage } from '@/pages/data-sources-page'
import { ExportsPage } from '@/pages/exports-page'
import { HomePage } from '@/pages/home-page'
import { NotFoundPage } from '@/pages/not-found-page'
import { ProjectDetailPage } from '@/pages/project-detail-page'
import { ProjectsPage } from '@/pages/projects-page'
import { AccountPage } from '@/features/auth/account-page'
import { AdminPage } from '@/features/admin/admin-page'
import { SettingsPage } from '@/pages/settings-page'
import { TemplatesPage } from '@/pages/templates-page'

// ECharts is large; only the pages that draw charts load it.
const DashboardViewerPage = lazy(() =>
  import('@/pages/dashboard-viewer-page').then((m) => ({ default: m.DashboardViewerPage })),
)
const DashboardWizardPage = lazy(() =>
  import('@/pages/dashboard-wizard-page').then((m) => ({ default: m.DashboardWizardPage })),
)
const SharedDashboardPage = lazy(() =>
  import('@/pages/shared-dashboard-page').then((m) => ({ default: m.SharedDashboardPage })),
)
const lazyPage = (el: React.ReactNode) => (
  <Suspense
    fallback={
      <div
        role="status"
        aria-label="Loading page"
        className="h-64 animate-pulse rounded-xl bg-muted"
      />
    }
  >
    {el}
  </Suspense>
)

export function AppRoutes() {
  return (
    <Routes>
      <Route path="reset-password" element={<ResetPasswordPage />} />
      <Route path="shared/:token" element={lazyPage(<SharedDashboardPage />)} />
      <Route element={<AuthGate />}>
        <Route element={<AppLayout />}>
          <Route index element={<HomePage />} />
          <Route path="projects" element={<ProjectsPage />} />
          <Route path="projects/:projectId" element={<ProjectDetailPage />} />
          <Route path="data-sources" element={<DataSourcesPage />} />
          <Route path="data-sources/:dataSourceId" element={<DataSourceExplorerPage />} />
          <Route path="calculations/:worksheetId" element={<CalculationWorkspacePage />} />
          <Route path="dashboards" element={<DashboardsPage />} />
          <Route path="dashboards/new" element={lazyPage(<DashboardWizardPage />)} />
          <Route path="dashboards/:dashboardId" element={lazyPage(<DashboardViewerPage />)} />
          <Route
            path="projects/:projectId/dashboards/new"
            element={lazyPage(<DashboardWizardPage />)}
          />
          <Route path="templates" element={<TemplatesPage />} />
          <Route path="ai-builder" element={<AiBuilderPage />} />
          <Route path="exports" element={<ExportsPage />} />
          <Route path="settings" element={<SettingsPage />} />
          <Route path="account" element={<AccountPage />} />
          <Route path="admin" element={<AdminPage />} />
          <Route path="*" element={<NotFoundPage />} />
        </Route>
      </Route>
    </Routes>
  )
}

export function App() {
  const [queryClient] = useState(createQueryClient)
  const preference = useThemeStore((s) => s.preference)

  useEffect(() => {
    applyTheme(preference)
    return watchSystemTheme()
  }, [preference])

  return (
    <QueryClientProvider client={queryClient}>
      <BrowserRouter>
        <AppRoutes />
        <Toaster />
      </BrowserRouter>
    </QueryClientProvider>
  )
}
