/**
 * Confirms before browser Back/Forward leaves a page with unsaved changes.
 *
 * Why this is a module that runs at app start and not an effect inside the editor: React Router listens for
 * `popstate` too, and the browser calls window listeners in registration order. If the guard were registered
 * when the editor mounts, the router's listener would run first, unmount the editor (removing the guard) and
 * the person would never be asked. This listener is registered when the app boots, before the router's, and is
 * switched on and off by `setHistoryGuard`.
 *
 * Limits: this uses `window.confirm` (the browser's own dialog); the browser may suppress dialogs.
 */
const MESSAGE = 'You have unsaved changes. Leave this dashboard and discard them?'

let active = false
let restoring = false
let known: number | undefined

const position = (): number | undefined => {
  const idx = (window.history.state as { idx?: number } | null)?.idx
  return typeof idx === 'number' ? idx : undefined
}

function onPopState(e: PopStateEvent) {
  if (!active) return
  if (restoring) {
    // the popstate caused by putting the history position back: the router must not see it either
    restoring = false
    e.stopImmediatePropagation()
    return
  }
  const next = position()
  if (window.confirm(MESSAGE)) {
    known = next
    return
  }
  e.stopImmediatePropagation()
  const delta = next !== undefined && known !== undefined ? next - known : -1
  if (delta === 0) return
  restoring = true
  window.history.go(-delta)
}

if (typeof window !== 'undefined') window.addEventListener('popstate', onPopState)

export function setHistoryGuard(on: boolean): void {
  active = on
  restoring = false
  if (on) known = position()
}

export { MESSAGE as UNSAVED_MESSAGE }
