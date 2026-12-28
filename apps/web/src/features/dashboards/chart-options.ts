import type { EChartsCoreOption } from 'echarts/core'
import type { ChartTheme } from '@/features/dashboards/chart-theme'
import type {
  ChartPayload,
  ScatterPayload,
  Visualization,
  WidgetConfiguration,
} from '@/features/dashboards/types'

export const EMPTY_LABEL = '(empty)'

/** Numbers are used only to position marks; every shown value is the server's own display string. */
const num = (v: string | null): number | null => (v === null ? null : Number(v))

export const categoryLabel = (c: string | null) => (c === null ? EMPTY_LABEL : c)
export const categoryFromLabel = (l: string): string | null => (l === EMPTY_LABEL ? null : l)

function base(theme: ChartTheme, cfg: WidgetConfiguration) {
  return {
    color: theme.palette,
    backgroundColor: 'transparent',
    textStyle: { color: theme.text },
    aria: { enabled: false },
    tooltip: cfg.show_tooltip
      ? {
          trigger: 'item' as const,
          confine: true,
          backgroundColor: theme.card,
          borderColor: theme.border,
          textStyle: { color: theme.text },
        }
      : { show: false },
  }
}

function axisStyle(theme: ChartTheme) {
  return {
    axisLine: { lineStyle: { color: theme.border } },
    axisLabel: { color: theme.muted },
    splitLine: { lineStyle: { color: theme.border } },
    nameTextStyle: { color: theme.muted },
  }
}

/** With an active selection the unselected categories are dimmed (never hidden or changed). */
const DIM = 0.35
const isDimmed = (selected: (string | null)[] | undefined, c: string | null) =>
  Boolean(selected && selected.length > 0 && !selected.includes(c))

export function buildCartesian(
  viz: Extract<Visualization, 'bar' | 'horizontal_bar' | 'line' | 'area'>,
  data: ChartPayload,
  cfg: WidgetConfiguration,
  theme: ChartTheme,
  selected?: (string | null)[],
): EChartsCoreOption {
  const cats = data.categories.map(categoryLabel)
  const horizontal = viz === 'horizontal_bar'
  const category = {
    type: 'category' as const,
    data: cats,
    name: cfg.x_axis_title ?? undefined,
    inverse: horizontal,
    ...axisStyle(theme),
  }
  const value = {
    type: 'value' as const,
    name: cfg.y_axis_title ?? undefined,
    ...axisStyle(theme),
  }
  return {
    ...base(theme, cfg),
    tooltip: cfg.show_tooltip
      ? {
          trigger: 'axis' as const,
          confine: true,
          backgroundColor: theme.card,
          borderColor: theme.border,
          textStyle: { color: theme.text },
          // Show the server-formatted display values, never re-formatted numbers.
          formatter: (params: unknown) => {
            const list = (Array.isArray(params) ? params : [params]) as {
              axisValueLabel: string
              seriesName: string
              dataIndex: number
              seriesIndex: number
              marker: string
            }[]
            const rows = list.map((p) => {
              const shown = data.series[p.seriesIndex]?.displays[p.dataIndex]
              return `${p.marker}${esc(p.seriesName)}: <b>${shown === null || shown === undefined ? 'no value' : esc(shown)}</b>`
            })
            return `${esc(list[0]?.axisValueLabel ?? '')}<br/>${rows.join('<br/>')}`
          },
        }
      : { show: false },
    legend:
      cfg.show_legend && data.series.length > 1
        ? { top: 0, textStyle: { color: theme.muted } }
        : { show: false },
    grid: {
      left: 8,
      right: 16,
      top: data.series.length > 1 && cfg.show_legend ? 32 : 16,
      bottom: 8,
      containLabel: true,
    },
    xAxis: horizontal ? value : category,
    yAxis: horizontal ? category : value,
    series: data.series.map((s) => ({
      name: s.name,
      type: viz === 'line' || viz === 'area' ? 'line' : 'bar',
      smooth: cfg.smooth && (viz === 'line' || viz === 'area'),
      areaStyle: viz === 'area' ? { opacity: 0.25 } : undefined,
      showSymbol: viz === 'line' || viz === 'area' ? data.categories.length <= 40 : undefined,
      connectNulls: false, // a missing value stays a gap; it is never drawn as zero
      label: cfg.show_labels
        ? {
            show: true,
            color: theme.muted,
            formatter: (p: { dataIndex: number }) => s.displays[p.dataIndex] ?? '',
          }
        : undefined,
      data:
        viz === 'bar' || viz === 'horizontal_bar'
          ? s.values.map((v, i) => ({
              value: num(v),
              itemStyle: isDimmed(selected, data.categories[i] ?? null)
                ? { opacity: DIM }
                : undefined,
            }))
          : s.values.map(num),
    })),
  }
}

export function buildPie(
  donut: boolean,
  data: ChartPayload,
  cfg: WidgetConfiguration,
  theme: ChartTheme,
  selected?: (string | null)[],
): EChartsCoreOption {
  const s = data.series[0]
  return {
    ...base(theme, cfg),
    tooltip: cfg.show_tooltip
      ? {
          trigger: 'item' as const,
          confine: true,
          backgroundColor: theme.card,
          borderColor: theme.border,
          textStyle: { color: theme.text },
          formatter: (p: unknown) => {
            const i = (p as { dataIndex: number; percent: number }).dataIndex
            const pct = (p as { percent: number }).percent
            return `${esc(categoryLabel(data.categories[i] ?? null))}: <b>${esc(s?.displays[i] ?? 'no value')}</b> (${pct}%)`
          },
        }
      : { show: false },
    legend: cfg.show_legend
      ? { bottom: 0, type: 'scroll' as const, textStyle: { color: theme.muted } }
      : { show: false },
    series: [
      {
        type: 'pie',
        radius: donut ? ['48%', '72%'] : '70%',
        center: ['50%', cfg.show_legend ? '45%' : '50%'],
        label: { show: cfg.show_labels, color: theme.muted },
        itemStyle: { borderColor: theme.card, borderWidth: 2 },
        // A slice with no value is omitted from the data (it has no size), and said so in the table.
        data: data.categories.flatMap((c, i) => {
          const v = s ? num(s.values[i] ?? null) : null
          return v === null
            ? []
            : [
                {
                  name: categoryLabel(c),
                  value: v,
                  itemStyle: isDimmed(selected, c) ? { opacity: DIM } : undefined,
                },
              ]
        }),
      },
    ],
  }
}

export function buildScatter(
  data: ScatterPayload,
  cfg: WidgetConfiguration,
  theme: ChartTheme,
): EChartsCoreOption {
  const pts = data.points.filter((p) => p.x !== null && p.y !== null)
  return {
    ...base(theme, cfg),
    tooltip: cfg.show_tooltip
      ? {
          trigger: 'item' as const,
          confine: true,
          backgroundColor: theme.card,
          borderColor: theme.border,
          textStyle: { color: theme.text },
          formatter: (p: unknown) => {
            const i = (p as { dataIndex: number }).dataIndex
            const pt = pts[i]
            if (!pt) return ''
            return `${esc(categoryLabel(pt.label))}<br/>${esc(data.x_name)}: <b>${esc(pt.x_display ?? '')}</b><br/>${esc(data.y_name)}: <b>${esc(pt.y_display ?? '')}</b>`
          },
        }
      : { show: false },
    grid: { left: 8, right: 16, top: 16, bottom: 8, containLabel: true },
    xAxis: {
      type: 'value',
      name: cfg.x_axis_title ?? data.x_name,
      nameLocation: 'middle',
      nameGap: 28,
      scale: true,
      ...axisStyle(theme),
    },
    yAxis: {
      type: 'value',
      name: cfg.y_axis_title ?? data.y_name,
      scale: true,
      ...axisStyle(theme),
    },
    series: [
      {
        type: 'scatter',
        symbolSize: 11,
        data: pts.map((p) => [Number(p.x), Number(p.y)]),
      },
    ],
  }
}

function esc(s: string): string {
  return s.replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`)
}
