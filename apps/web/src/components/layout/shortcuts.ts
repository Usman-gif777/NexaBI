/** "g" then a letter goes to a page (like Gmail); "?" lists them. Never fires while typing or with Ctrl/Alt/Meta. */
export const GO_SHORTCUTS: { key: string; to: string; label: string }[] = [
  { key: 'h', to: '/', label: 'Home' },
  { key: 'p', to: '/projects', label: 'My Projects' },
  { key: 'd', to: '/dashboards', label: 'My Dashboards' },
  { key: 's', to: '/data-sources', label: 'Data Sources' },
  { key: 'e', to: '/exports', label: 'Exports' },
  { key: 'a', to: '/account', label: 'Account' },
]

export function isTypingTarget(t: EventTarget | null): boolean {
  if (!(t instanceof HTMLElement)) return false
  return t.isContentEditable || ['INPUT', 'TEXTAREA', 'SELECT'].includes(t.tagName)
}
