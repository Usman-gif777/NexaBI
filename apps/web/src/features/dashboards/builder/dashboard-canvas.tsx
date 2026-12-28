import type { ReactNode } from 'react'
import ReactGridLayout, { useContainerWidth, verticalCompactor } from 'react-grid-layout'
import 'react-grid-layout/css/styles.css'
import type { DraftWidget } from '@/features/dashboards/builder/editor-state'
import {
  GRID_MARGIN,
  ROW_HEIGHT,
  changedLayouts,
  deviceFor,
  flowLayout,
  readingOrder,
  toGridItems,
} from '@/features/dashboards/builder/layout-utils'
import type { Layout } from '@/features/dashboards/types'
import { GRID_COLUMNS } from '@/features/dashboards/types'

export const DRAG_HANDLE = 'widget-drag-handle'

/**
 * The widgets on the stored 12-column grid.
 * - Desktop: React Grid Layout; drag and resize only while editing.
 * - Tablet: the same layout flowed into 6 columns (display only).
 * - Mobile: one column in reading order.
 * Only the desktop layout is ever saved; nothing is configured per device.
 */
export function DashboardCanvas({
  widgets,
  editing,
  renderWidget,
  onLayoutCommit,
}: {
  widgets: DraftWidget[]
  editing: boolean
  renderWidget: (w: DraftWidget) => ReactNode
  onLayoutCommit: (items: { id: string; layout: Layout }[]) => void
}) {
  const { width, containerRef } = useContainerWidth({ initialWidth: 1100 })
  // Before the container has been measured (width 0) fall back to the desktop arrangement.
  const device = deviceFor(width > 0 ? width : 1100)

  const commit = (next: readonly { i: string; x: number; y: number; w: number; h: number }[]) => {
    const changed = changedLayouts(widgets, next)
    if (changed.length > 0) onLayoutCommit(changed)
  }

  return (
    <div ref={containerRef} data-testid="dashboard-canvas" data-device={device} className="w-full">
      {device === 'mobile' ? (
        <div className="flex flex-col gap-4">
          {readingOrder(widgets).map((w) => (
            <div
              key={w.id}
              data-widget-id={w.id}
              style={{ height: Math.max(w.layout.h, 3) * ROW_HEIGHT }}
              className="min-w-0"
            >
              {renderWidget(w)}
            </div>
          ))}
        </div>
      ) : (
        <ReactGridLayout
          width={width}
          layout={device === 'tablet' ? flowLayout(widgets, 6) : toGridItems(widgets)}
          gridConfig={{
            cols: device === 'tablet' ? 6 : GRID_COLUMNS,
            rowHeight: ROW_HEIGHT,
            margin: [GRID_MARGIN, GRID_MARGIN],
            containerPadding: [0, 0],
          }}
          dragConfig={{ enabled: editing && device === 'desktop', handle: `.${DRAG_HANDLE}` }}
          resizeConfig={{ enabled: editing && device === 'desktop' }}
          compactor={verticalCompactor}
          // One history entry per gesture: commit only when the drag/resize ends.
          onDragStop={(layout) => commit(layout)}
          onResizeStop={(layout) => commit(layout)}
        >
          {widgets.map((w) => (
            <div key={w.id} data-widget-id={w.id} className="min-w-0">
              {renderWidget(w)}
            </div>
          ))}
        </ReactGridLayout>
      )}
    </div>
  )
}
