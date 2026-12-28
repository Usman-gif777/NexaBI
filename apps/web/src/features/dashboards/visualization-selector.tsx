import { Badge } from '@/components/ui/badge'
import { useRecommendations } from '@/features/dashboards/api'
import type { FieldRef } from '@/features/calculations/types'
import {
  VIZ_LABELS,
  type MeasureSpec,
  type Purpose,
  type Visualization,
} from '@/features/dashboards/types'

/**
 * Lists every visualization with the server's reason. Valid alternatives can be chosen;
 * invalid ones are disabled and say why. The recommended one is marked.
 */
export function VisualizationSelector({
  worksheetId,
  purpose,
  dimension,
  measures,
  value,
  onChange,
  idPrefix,
}: {
  worksheetId: string
  purpose: Purpose
  dimension: FieldRef | null | undefined
  measures: MeasureSpec[]
  value: Visualization
  onChange: (v: Visualization) => void
  idPrefix: string
}) {
  const q = useRecommendations(worksheetId, purpose, dimension, measures)
  if (q.isPending) return <p className="text-xs text-muted-foreground">Checking chart options…</p>
  if (q.isError)
    return (
      <p role="alert" className="text-xs text-destructive">
        Could not load chart options.
      </p>
    )
  const cur = q.data.options.find((o) => o.visualization === value)
  return (
    <fieldset className="space-y-1.5">
      <legend className="sr-only">Chart type</legend>
      <div className="flex flex-wrap gap-1.5" role="radiogroup" aria-label="Chart type">
        {q.data.options
          .filter((o) => o.visualization !== 'kpi')
          .map((o) => (
            <label
              key={o.visualization}
              title={o.reason}
              className={`flex cursor-pointer items-center gap-1.5 rounded-md border px-2.5 py-1 text-xs ${
                o.visualization === value ? 'border-primary bg-primary/10' : ''
              } ${o.valid ? '' : 'cursor-not-allowed opacity-50'}`}
            >
              <input
                type="radio"
                className="sr-only"
                name={`${idPrefix}-viz`}
                value={o.visualization}
                checked={o.visualization === value}
                disabled={!o.valid}
                onChange={() => onChange(o.visualization)}
              />
              {VIZ_LABELS[o.visualization]}
              {o.recommended && <Badge variant="success">Recommended</Badge>}
            </label>
          ))}
      </div>
      {cur && <p className="text-xs text-muted-foreground">{cur.reason}</p>}
      {cur?.warnings.map((w) => (
        <p key={w} className="text-xs text-foreground" role="note">
          ⚠ {w}
        </p>
      ))}
    </fieldset>
  )
}
