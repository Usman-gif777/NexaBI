import { Label } from '@/components/ui/label'
import { Select } from '@/components/ui/select'
import { useKpis } from '@/features/calculations/api'
import type { DraftWidget } from '@/features/dashboards/builder/editor-state'
import { WorksheetPicker } from '@/features/dashboards/builder/worksheet-picker'

/**
 * Chooses which saved KPI a KPI widget shows. The value always comes from the KPI definition
 * through the BI engine; nothing here computes or caches a number.
 */
export function KPIConfigurationPanel({
  d,
  setD,
  projectId,
}: {
  d: DraftWidget
  setD: (w: DraftWidget) => void
  projectId: string
}) {
  const kpiId = d.source_definition.type === 'kpi' ? d.source_definition.kpi_id : ''
  const worksheetId = d.source_worksheet_id
  const kpis = useKpis(worksheetId ?? '')
  const list = kpis.data?.items ?? []
  const missing = Boolean(kpiId) && kpis.isSuccess && !list.some((k) => k.id === kpiId)
  const chosen = list.find((k) => k.id === kpiId)
  return (
    <div className="space-y-3">
      <WorksheetPicker
        idPrefix="kpi"
        projectId={projectId}
        value={worksheetId}
        onChange={(id) =>
          setD({ ...d, source_worksheet_id: id, source_definition: { type: 'kpi', kpi_id: '' } })
        }
      />
      {missing && (
        <p
          role="alert"
          className="rounded-md border border-destructive/40 bg-destructive/5 p-2 text-sm text-destructive"
        >
          The KPI this widget currently points to no longer exists on this worksheet. Choose a
          replacement KPI below (the old definition cannot be recovered here).
        </p>
      )}
      <div className="space-y-1.5">
        <Label htmlFor="kpi-select">KPI</Label>
        <Select
          id="kpi-select"
          value={missing ? '' : kpiId}
          disabled={!worksheetId || kpis.isPending}
          onChange={(e) => {
            const k = list.find((x) => x.id === e.target.value)
            setD({
              ...d,
              title: !d.title.trim() || d.title === 'New KPI' ? (k?.name ?? d.title) : d.title,
              source_definition: { type: 'kpi', kpi_id: e.target.value },
            })
          }}
        >
          <option value="">{worksheetId ? 'Select a KPI…' : 'Choose a worksheet first'}</option>
          {list.map((k) => (
            <option key={k.id} value={k.id}>
              {k.name}
            </option>
          ))}
        </Select>
        {worksheetId && kpis.isSuccess && list.length === 0 && (
          <p className="text-xs text-muted-foreground">
            This worksheet has no saved KPIs. Create one in the Calculation Workspace first.
          </p>
        )}
      </div>
      {chosen && (
        <p className="text-xs text-muted-foreground">
          {chosen.calculation_type} KPI · format {chosen.format_type}
          {chosen.calculation_type === 'comparison'
            ? '. The period comparison shown comes from this KPI’s own definition.'
            : '. This KPI has no period comparison, so none is shown.'}
        </p>
      )}
    </div>
  )
}
