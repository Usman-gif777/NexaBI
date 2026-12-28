import type { DraftWidget } from '@/features/dashboards/builder/editor-state'
import type { WidgetResult } from '@/features/dashboards/types'

export const isMissingKpi = (w: DraftWidget, r: WidgetResult | undefined) =>
  w.visualization_type === 'kpi' &&
  r?.status === 'unavailable' &&
  /no longer exists/i.test(r.message ?? '')
