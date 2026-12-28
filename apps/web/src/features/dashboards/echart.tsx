import { useEffect, useRef } from 'react'
import { BarChart, LineChart, PieChart, ScatterChart } from 'echarts/charts'
import { AriaComponent, GridComponent, LegendComponent, TooltipComponent } from 'echarts/components'
import * as echarts from 'echarts/core'
import type { EChartsCoreOption, ECharts } from 'echarts/core'
import { SVGRenderer } from 'echarts/renderers'

echarts.use([
  BarChart,
  LineChart,
  PieChart,
  ScatterChart,
  GridComponent,
  LegendComponent,
  TooltipComponent,
  AriaComponent,
  SVGRenderer,
])

interface Props {
  option: EChartsCoreOption
  ariaLabel: string
  onCategoryClick?: (name: string) => void
  height?: number | string
}

/**
 * Thin React wrapper around Apache ECharts. It only renders options built by `chart-options.ts`
 * from server-calculated data; it resizes with its container and follows the light/dark theme.
 */
export function EChart({ option, ariaLabel, onCategoryClick, height = '100%' }: Props) {
  const ref = useRef<HTMLDivElement>(null)
  const chart = useRef<ECharts | null>(null)
  const clickRef = useRef(onCategoryClick)
  useEffect(() => {
    clickRef.current = onCategoryClick
  })

  useEffect(() => {
    const el = ref.current
    if (!el) return
    const c = echarts.init(el, undefined, {
      renderer: 'svg',
      width: el.clientWidth || 300,
      height: el.clientHeight || 220,
    })
    chart.current = c
    c.on('click', (p) => {
      const name = (p as { name?: string }).name
      if (name !== undefined && clickRef.current) clickRef.current(name)
    })
    const ro = new ResizeObserver(() => {
      if (el.clientWidth > 0 && el.clientHeight > 0) c.resize()
    })
    ro.observe(el)
    return () => {
      ro.disconnect()
      c.dispose()
      chart.current = null
    }
  }, [])

  useEffect(() => {
    chart.current?.setOption(option, { notMerge: true })
  }, [option])

  return (
    <div
      ref={ref}
      role="img"
      aria-label={ariaLabel}
      data-testid="echart"
      style={{ height, width: '100%', minHeight: 160 }}
      className={onCategoryClick ? 'cursor-pointer' : undefined}
    />
  )
}
