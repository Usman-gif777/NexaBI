import { afterEach, describe, expect, it, vi } from 'vitest'
import { isDesktop, safeFilename, saveWithNativeDialog } from '@/lib/desktop'

afterEach(() => {
  delete (window as unknown as Record<string, unknown>).__TAURI_INTERNALS__
  vi.resetModules()
})

describe('desktop bridge', () => {
  it('is inert in a normal browser', async () => {
    expect(isDesktop()).toBe(false)
    expect(await saveWithNativeDialog('a.pdf', new Blob(['x']))).toBeNull()
  })

  it('makes safe Windows file names', () => {
    expect(safeFilename('Sales: Q1/Q2 <draft>?.pdf')).toBe('Sales_ Q1_Q2 _draft__.pdf')
    expect(safeFilename('..\\..\\evil.xlsx')).toBe('.._.._evil.xlsx')
    expect(safeFilename('con.csv')).toBe('_con.csv')
    expect(safeFilename('report. ')).toBe('report')
    expect(safeFilename('   ')).toBe('export')
    expect(safeFilename('x'.repeat(400)).length).toBe(150)
  })

  it('uses the native dialog and writes only the chosen file; cancel writes nothing', async () => {
    ;(window as unknown as Record<string, unknown>).__TAURI_INTERNALS__ = {}
    const save = vi
      .fn()
      .mockResolvedValueOnce('C:\\Users\\me\\Report.pdf')
      .mockResolvedValueOnce(null)
    const writeFile = vi.fn().mockResolvedValue(undefined)
    vi.doMock('@tauri-apps/plugin-dialog', () => ({ save }))
    vi.doMock('@tauri-apps/plugin-fs', () => ({ writeFile }))
    const mod = await import('@/lib/desktop')
    expect(mod.isDesktop()).toBe(true)
    expect(await mod.saveWithNativeDialog('Report.pdf', new Blob(['abc']))).toBe('saved')
    expect(save).toHaveBeenCalledWith(expect.objectContaining({ defaultPath: 'Report.pdf' }))
    expect(writeFile).toHaveBeenCalledWith('C:\\Users\\me\\Report.pdf', expect.any(Uint8Array))
    expect(await mod.saveWithNativeDialog('Report.pdf', new Blob(['abc']))).toBe('cancelled')
    expect(writeFile).toHaveBeenCalledTimes(1)
  })
})
