/**
 * Thin bridge to the Tauri desktop shell. In a normal browser every function here is a no-op or falls back to the
 * browser behaviour, so the web app is unchanged. The Tauri packages are imported lazily and only inside the desktop app.
 */

export interface DesktopInfo {
  version: string
  data_dir: string
  log_dir: string
  backend_running: boolean
}

export function isDesktop(): boolean {
  return typeof window !== 'undefined' && '__TAURI_INTERNALS__' in window
}

/** A file name that is safe on Windows: no path parts, no reserved characters, no trailing dots/spaces, never empty. */
export function safeFilename(name: string): string {
  const noControl = Array.from(name)
    .filter((ch) => ch.charCodeAt(0) >= 32)
    .join('')
  const cleaned = noControl
    .replace(/[<>:"/\\|?*]/g, '_')
    .replace(/[. ]+$/, '')
    .trim()
  const base = cleaned.slice(0, 150) || 'export'
  return /^(con|prn|aux|nul|com\d|lpt\d)(\.|$)/i.test(base) ? `_${base}` : base
}

export async function desktopInfo(): Promise<DesktopInfo | null> {
  if (!isDesktop()) return null
  const { invoke } = await import('@tauri-apps/api/core')
  return invoke<DesktopInfo>('desktop_info')
}

export type SaveResult = 'saved' | 'cancelled'

/** Desktop: native "Save as" dialog, then write exactly the chosen file. Returns null in a browser (caller falls back). */
export async function saveWithNativeDialog(
  filename: string,
  blob: Blob,
): Promise<SaveResult | null> {
  if (!isDesktop()) return null
  const [{ save }, { writeFile }] = await Promise.all([
    import('@tauri-apps/plugin-dialog'),
    import('@tauri-apps/plugin-fs'),
  ])
  const ext = /\.([A-Za-z0-9]{1,5})$/.exec(filename)?.[1]
  const path = await save({
    defaultPath: safeFilename(filename),
    filters: ext ? [{ name: ext.toUpperCase(), extensions: [ext.toLowerCase()] }] : undefined,
  })
  if (!path) return 'cancelled'
  await writeFile(path, new Uint8Array(await blob.arrayBuffer()))
  return 'saved'
}
