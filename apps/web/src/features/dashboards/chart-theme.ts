import { useEffect, useState } from 'react'

export interface ChartTheme {
  dark: boolean
  text: string
  muted: string
  border: string
  card: string
  palette: string[]
}

const FALLBACK = {
  light: { text: '#1e293b', muted: '#64748b', border: '#e2e8f0', card: '#ffffff' },
  dark: { text: '#f1f5f9', muted: '#94a3b8', border: '#334155', card: '#1e293b' },
}

/** Resolve any CSS colour (including oklch) to something ECharts can parse. */
function resolve(el: HTMLElement, token: string, fallback: string): string {
  const raw = getComputedStyle(el).getPropertyValue(token).trim()
  if (!raw) return fallback
  if (raw.startsWith('#') || raw.startsWith('rgb')) return raw
  if (/jsdom/i.test(navigator.userAgent)) return fallback
  try {
    const canvas = document.createElement('canvas')
    canvas.width = canvas.height = 1
    const ctx = canvas.getContext('2d')
    if (!ctx) return fallback
    ctx.fillStyle = raw
    ctx.fillRect(0, 0, 1, 1)
    const [r, g, b] = ctx.getImageData(0, 0, 1, 1).data
    return `rgb(${r}, ${g}, ${b})`
  } catch {
    return fallback
  }
}

export function readChartTheme(el: HTMLElement = document.documentElement): ChartTheme {
  const dark = document.documentElement.classList.contains('dark')
  const f = dark ? FALLBACK.dark : FALLBACK.light
  return {
    dark,
    text: resolve(el, '--foreground', f.text),
    muted: resolve(el, '--muted-foreground', f.muted),
    border: resolve(el, '--border', f.border),
    card: resolve(el, '--card', f.card),
    palette: [1, 2, 3, 4, 5, 6].map((i) => resolve(el, `--chart-${i}`, '#2563eb')),
  }
}

/** Re-render when the html `dark` class changes. */
export function useChartTheme(): ChartTheme {
  const [theme, setTheme] = useState<ChartTheme>(() => readChartTheme())
  useEffect(() => {
    const update = () => setTheme(readChartTheme())
    const obs = new MutationObserver(update)
    obs.observe(document.documentElement, { attributes: true, attributeFilter: ['class'] })
    return () => obs.disconnect()
  }, [])
  return theme
}
