import { beforeEach, describe, expect, it } from 'vitest'
import { THEME_STORAGE_KEY, useThemeStore } from '@/lib/theme-store'

describe('theme store', () => {
  beforeEach(() => {
    localStorage.clear()
    useThemeStore.setState({ preference: 'system' })
    document.documentElement.classList.remove('dark')
  })

  it('applies the dark class and persists the preference', () => {
    useThemeStore.getState().setPreference('dark')
    expect(document.documentElement.classList.contains('dark')).toBe(true)
    const saved = JSON.parse(localStorage.getItem(THEME_STORAGE_KEY) ?? '{}')
    expect(saved.state.preference).toBe('dark')
  })

  it('removes the dark class for light mode', () => {
    useThemeStore.getState().setPreference('dark')
    useThemeStore.getState().setPreference('light')
    expect(document.documentElement.classList.contains('dark')).toBe(false)
  })

  it('restores a saved preference on rehydrate', async () => {
    localStorage.setItem(
      THEME_STORAGE_KEY,
      JSON.stringify({ state: { preference: 'dark' }, version: 0 }),
    )
    await useThemeStore.persist.rehydrate()
    expect(useThemeStore.getState().preference).toBe('dark')
    expect(document.documentElement.classList.contains('dark')).toBe(true)
  })
})
