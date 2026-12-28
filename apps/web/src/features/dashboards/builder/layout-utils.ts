import type { LayoutItem } from 'react-grid-layout'
import type { DraftWidget } from '@/features/dashboards/builder/editor-state'
import type { Layout } from '@/features/dashboards/types'
import { GRID_COLUMNS } from '@/features/dashboards/types'

export const ROW_HEIGHT = 80
export const GRID_MARGIN = 16
/** Width breakpoints (px of the dashboard area): editing with drag/resize needs `desktop`. */
export const DESKTOP_MIN = 1024
export const TABLET_MIN = 640

export type Device = 'desktop' | 'tablet' | 'mobile'
export const deviceFor = (width: number): Device =>
  width >= DESKTOP_MIN ? 'desktop' : width >= TABLET_MIN ? 'tablet' : 'mobile'

export const readingOrder = <T extends { layout: Layout }>(widgets: T[]): T[] =>
  [...widgets].sort((a, b) => a.layout.y - b.layout.y || a.layout.x - b.layout.x)

export function toGridItems(widgets: DraftWidget[]): LayoutItem[] {
  return widgets.map((w) => ({
    i: w.id,
    x: w.layout.x,
    y: w.layout.y,
    w: w.layout.w,
    h: w.layout.h,
    minW: Math.min(w.layout.min_w ?? 2, w.layout.w),
    minH: Math.min(w.layout.min_h ?? 2, w.layout.h),
  }))
}

/** Layout items to save after a drag/resize: only widgets whose box actually changed. */
export function changedLayouts(
  widgets: DraftWidget[],
  next: readonly { i: string; x: number; y: number; w: number; h: number }[],
): { id: string; layout: Layout }[] {
  const by = new Map(widgets.map((w) => [w.id, w]))
  const out: { id: string; layout: Layout }[] = []
  for (const n of next) {
    const w = by.get(n.i)
    if (!w) continue
    const l = w.layout
    if (l.x !== n.x || l.y !== n.y || l.w !== n.w || l.h !== n.h) {
      out.push({ id: n.i, layout: { ...l, x: n.x, y: n.y, w: n.w, h: n.h } })
    }
  }
  return out
}

/**
 * Tablet arrangement: the saved desktop layout flowed into fewer columns in reading order.
 * It is derived for display only and never saved (there is no separate mobile/tablet configuration).
 */
export function flowLayout(widgets: DraftWidget[], cols: number): LayoutItem[] {
  const out: LayoutItem[] = []
  let x = 0
  let y = 0
  let rowH = 0
  for (const w of readingOrder(widgets)) {
    const width = Math.min(
      cols,
      Math.max(Math.ceil((w.layout.w / GRID_COLUMNS) * cols), Math.min(3, cols)),
    )
    if (x + width > cols) {
      x = 0
      y += rowH
      rowH = 0
    }
    out.push({ i: w.id, x, y, w: width, h: w.layout.h, static: true })
    x += width
    rowH = Math.max(rowH, w.layout.h)
  }
  return out
}
