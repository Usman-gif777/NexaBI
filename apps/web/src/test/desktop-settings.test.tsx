import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { DesktopSettingsSection } from '@/features/desktop/desktop-settings-section'

afterEach(() => {
  delete (window as unknown as Record<string, unknown>).__TAURI_INTERNALS__
  vi.resetModules()
  vi.doUnmock('@tauri-apps/api/core')
})

const wrap = (ui: React.ReactNode) =>
  render(<QueryClientProvider client={new QueryClient()}>{ui}</QueryClientProvider>)

describe('DesktopSettingsSection', () => {
  it('renders nothing in the browser', () => {
    wrap(<DesktopSettingsSection />)
    expect(screen.queryByTestId('desktop-settings')).not.toBeInTheDocument()
  })

  it('shows version, engine state and data folders inside the desktop app', async () => {
    ;(window as unknown as Record<string, unknown>).__TAURI_INTERNALS__ = {}
    vi.doMock('@tauri-apps/api/core', () => ({
      invoke: vi.fn().mockResolvedValue({
        version: '0.9.0',
        data_dir: 'C:\\Users\\me\\AppData\\Local\\com.nexabi.desktop',
        log_dir: 'C:\\Users\\me\\AppData\\Local\\com.nexabi.desktop\\logs',
        backend_running: true,
      }),
    }))
    const { DesktopSettingsSection: Section } =
      await import('@/features/desktop/desktop-settings-section')
    wrap(<Section />)
    expect(await screen.findByText('0.9.0')).toBeInTheDocument()
    expect(screen.getByText('Running')).toBeInTheDocument()
    expect(screen.getByText(/com\.nexabi\.desktop$/)).toBeInTheDocument()
    expect(screen.getByText(/without an internet connection/)).toBeInTheDocument()
  })
})
