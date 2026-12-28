import { useMemo, useState } from 'react'
import { Button } from '@/components/ui/button'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Select } from '@/components/ui/select'
import { Textarea } from '@/components/ui/textarea'
import { ChartConfigurationPanel } from '@/features/dashboards/builder/chart-configuration-panel'
import { layoutProblem, readiness } from '@/features/dashboards/builder/config-utils'
import {
  bodyOf,
  DEFAULT_CONFIGURATION,
  type DraftWidget,
} from '@/features/dashboards/builder/editor-state'
import { KPIConfigurationPanel } from '@/features/dashboards/builder/kpi-configuration-panel'
import type { Layout, NumberFormat, WidgetConfiguration } from '@/features/dashboards/types'
import { DEFAULT_NUMBER_FORMAT, VIZ_LABELS } from '@/features/dashboards/types'
import { VisualizationPreview } from '@/features/dashboards/visualization-preview'
import { useDebounced } from '@/lib/use-debounced'

const CURRENCIES = ['USD', 'EUR', 'GBP', 'JPY', 'INR', 'PKR', 'CNY', 'CAD', 'AUD']

function Section({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <section className="space-y-2 border-t pt-3">
      <h3 className="text-sm font-semibold">{title}</h3>
      {children}
    </section>
  )
}

/**
 * Edits one widget (new or existing) on a local copy; nothing reaches the dashboard draft
 * until "Apply", so cancelling leaves the dashboard and its undo history untouched.
 */
export function WidgetConfigurationPanel({
  projectId,
  initial,
  isNew,
  otherLayouts,
  onApply,
  onCancel,
}: {
  projectId: string
  initial: DraftWidget
  isNew: boolean
  otherLayouts: Layout[]
  onApply: (w: DraftWidget) => void
  onCancel: () => void
}) {
  const [d, setD] = useState(initial)
  const isKpi = d.visualization_type === 'kpi'
  const cfg = d.configuration
  const nf = cfg.number_format ?? DEFAULT_NUMBER_FORMAT
  const setCfg = (patch: Partial<WidgetConfiguration>) =>
    setD({ ...d, configuration: { ...DEFAULT_CONFIGURATION, ...cfg, ...patch } })
  const setNf = (patch: Partial<NumberFormat>) => setCfg({ number_format: { ...nf, ...patch } })
  const setLayout = (patch: Partial<Layout>) => setD({ ...d, layout: { ...d.layout, ...patch } })

  const missing = readiness(d)
  const lProblem = layoutProblem(d.layout, otherLayouts)
  // Debounce the draft itself, and judge readiness on the same snapshot that is sent: otherwise, for a moment
  // after the widget becomes complete, the preview would send the previous (incomplete) body and get a 422.
  const settled = useDebounced(d, 400)
  const previewMissing = readiness(settled)
  const previewBody = useMemo(() => bodyOf(settled, false), [settled])
  const isChart = !isKpi && d.visualization_type !== 'table'
  const numeric = (id: string, label: string, key: keyof Layout) => (
    <div className="space-y-1">
      <Label htmlFor={id} className="text-xs">
        {label}
      </Label>
      <Input
        id={id}
        type="number"
        min={0}
        value={d.layout[key] ?? ''}
        onChange={(e) => setLayout({ [key]: e.target.value === '' ? 0 : Number(e.target.value) })}
      />
    </div>
  )

  return (
    <Dialog open onOpenChange={(o) => !o && onCancel()}>
      <DialogContent className="max-h-dvh w-full max-w-2xl overflow-y-auto">
        <DialogHeader>
          <DialogTitle>
            {isNew ? 'Add' : 'Configure'} {VIZ_LABELS[d.visualization_type].toLowerCase()}
          </DialogTitle>
          <DialogDescription>
            Changes apply to the dashboard draft when you press Apply. Values always come from the
            calculation engine.
          </DialogDescription>
        </DialogHeader>
        <div className="space-y-4 text-sm">
          <div className="grid gap-3">
            <div className="space-y-1.5">
              <Label htmlFor="w-title">Title</Label>
              <Input
                id="w-title"
                value={d.title}
                maxLength={120}
                onChange={(e) => setD({ ...d, title: e.target.value })}
              />
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="w-desc">Description (optional)</Label>
              <Textarea
                id="w-desc"
                value={d.description}
                rows={2}
                maxLength={1000}
                onChange={(e) => setD({ ...d, description: e.target.value })}
              />
            </div>
          </div>

          <Section title={isKpi ? 'KPI' : 'Data'}>
            {isKpi ? (
              <KPIConfigurationPanel d={d} setD={setD} projectId={projectId} />
            ) : (
              <ChartConfigurationPanel d={d} setD={setD} projectId={projectId} />
            )}
          </Section>

          <Section title="Number format">
            <div className="grid gap-3 sm:grid-cols-4">
              <div className="space-y-1">
                <Label htmlFor="nf-style" className="text-xs">
                  Style
                </Label>
                <Select
                  id="nf-style"
                  value={nf.style}
                  onChange={(e) =>
                    setNf({
                      style: e.target.value as NumberFormat['style'],
                      currency: e.target.value === 'currency' ? (nf.currency ?? 'USD') : null,
                    })
                  }
                >
                  <option value="auto">Automatic</option>
                  <option value="number">Number</option>
                  <option value="currency">Currency</option>
                  <option value="percent">Percent sign</option>
                </Select>
              </div>
              <div className="space-y-1">
                <Label htmlFor="nf-decimals" className="text-xs">
                  Decimals
                </Label>
                <Input
                  id="nf-decimals"
                  type="number"
                  min={0}
                  max={6}
                  placeholder="auto"
                  disabled={nf.style === 'auto'}
                  value={nf.decimals ?? ''}
                  onChange={(e) =>
                    setNf({
                      decimals:
                        e.target.value === ''
                          ? null
                          : Math.min(6, Math.max(0, Number(e.target.value))),
                    })
                  }
                />
              </div>
              {nf.style === 'currency' && (
                <div className="space-y-1">
                  <Label htmlFor="nf-currency" className="text-xs">
                    Currency
                  </Label>
                  <Select
                    id="nf-currency"
                    value={nf.currency ?? 'USD'}
                    onChange={(e) => setNf({ currency: e.target.value })}
                  >
                    {CURRENCIES.map((c) => (
                      <option key={c} value={c}>
                        {c}
                      </option>
                    ))}
                  </Select>
                </div>
              )}
              <label className="flex items-end gap-2 pb-2 text-sm">
                <input
                  type="checkbox"
                  checked={nf.thousands}
                  disabled={nf.style === 'auto'}
                  onChange={(e) => setNf({ thousands: e.target.checked })}
                />
                Thousands separator
              </label>
            </div>
            <p className="text-xs text-muted-foreground">
              Formatting only changes how the exact calculated value is shown. “Percent sign” adds %
              to the value as it is; it does not multiply by 100.
            </p>
          </Section>

          {!isKpi && (
            <Section title="Display">
              <div className="grid gap-2 sm:grid-cols-2">
                {(
                  [
                    ['show_legend', 'Show legend'],
                    ['show_labels', 'Show value labels'],
                    ['show_tooltip', 'Show tooltips'],
                    ...(d.visualization_type === 'line' || d.visualization_type === 'area'
                      ? [['smooth', 'Smooth lines']]
                      : []),
                  ] as [keyof WidgetConfiguration, string][]
                ).map(([k, label]) => (
                  <label key={k} className="flex items-center gap-2">
                    <input
                      type="checkbox"
                      checked={Boolean(cfg[k])}
                      onChange={(e) => setCfg({ [k]: e.target.checked })}
                    />
                    {label}
                  </label>
                ))}
              </div>
              {isChart && d.visualization_type !== 'pie' && d.visualization_type !== 'donut' && (
                <div className="grid gap-3 sm:grid-cols-2">
                  <div className="space-y-1">
                    <Label htmlFor="x-title" className="text-xs">
                      Category axis title
                    </Label>
                    <Input
                      id="x-title"
                      value={cfg.x_axis_title ?? ''}
                      maxLength={80}
                      onChange={(e) => setCfg({ x_axis_title: e.target.value || null })}
                    />
                  </div>
                  <div className="space-y-1">
                    <Label htmlFor="y-title" className="text-xs">
                      Value axis title
                    </Label>
                    <Input
                      id="y-title"
                      value={cfg.y_axis_title ?? ''}
                      maxLength={80}
                      onChange={(e) => setCfg({ y_axis_title: e.target.value || null })}
                    />
                  </div>
                </div>
              )}
              {d.visualization_type === 'table' && (
                <div className="space-y-1">
                  <Label htmlFor="page-size" className="text-xs">
                    Rows per page
                  </Label>
                  <Select
                    id="page-size"
                    value={String(cfg.table_page_size)}
                    onChange={(e) => setCfg({ table_page_size: Number(e.target.value) })}
                  >
                    {[5, 10, 25, 50].map((n) => (
                      <option key={n} value={n}>
                        {n}
                      </option>
                    ))}
                  </Select>
                </div>
              )}
            </Section>
          )}

          <Section title="Position and size">
            <div className="grid grid-cols-3 gap-2 sm:grid-cols-6">
              {numeric('l-x', 'Column (x)', 'x')}
              {numeric('l-y', 'Row (y)', 'y')}
              {numeric('l-w', 'Width', 'w')}
              {numeric('l-h', 'Height', 'h')}
              {numeric('l-minw', 'Min width', 'min_w')}
              {numeric('l-minh', 'Min height', 'min_h')}
            </div>
            <p
              className={lProblem ? 'text-xs text-destructive' : 'text-xs text-muted-foreground'}
              role={lProblem ? 'alert' : undefined}
            >
              {lProblem ??
                'The grid has 12 columns. You can also drag and resize the widget on the canvas.'}
            </p>
          </Section>

          <Section title="Preview">
            {missing || previewMissing ? (
              <p className="text-xs text-muted-foreground">{missing ?? 'Updating preview…'}</p>
            ) : (
              <VisualizationPreview projectId={projectId} body={previewBody} />
            )}
          </Section>
        </div>
        <DialogFooter className="gap-2">
          <Button type="button" variant="ghost" onClick={onCancel}>
            Cancel
          </Button>
          <Button
            type="button"
            disabled={Boolean(missing) || Boolean(lProblem)}
            onClick={() => onApply(d)}
          >
            {isNew ? 'Add widget' : 'Apply'}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}
