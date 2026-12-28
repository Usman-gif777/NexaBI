import { ArrowDown, ArrowUp, Plus, Trash2 } from 'lucide-react'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Label } from '@/components/ui/label'
import { Select } from '@/components/ui/select'
import { useFieldCatalog } from '@/features/calculations/api'
import type { CatalogField, FieldRef, Grain } from '@/features/calculations/types'
import { AGG_LABELS } from '@/features/calculations/utils'
import {
  DRILL_VISUALIZATIONS,
  MAX_DRILL_LEVELS,
  MAX_MEASURES,
  emptyAggregation,
  isDateField,
  purposeOf,
  withVisualization,
} from '@/features/dashboards/builder/config-utils'
import type { DraftWidget } from '@/features/dashboards/builder/editor-state'
import { WorksheetPicker } from '@/features/dashboards/builder/worksheet-picker'
import type { MeasureSpec, SourceDefinition, Visualization } from '@/features/dashboards/types'
import { VisualizationSelector } from '@/features/dashboards/visualization-selector'

const GRAINS: Grain[] = ['year', 'quarter', 'month', 'week', 'day', 'month_name', 'year_month']
const col = (id: string): FieldRef => ({ kind: 'column', id })

type Agg = Extract<SourceDefinition, { type: 'aggregation' }>

/**
 * Data selection for chart and table widgets. Only fields and aggregations the server's
 * field catalog says are valid for the field's type are offered (for example no Sum on text).
 */
export function ChartConfigurationPanel({
  d,
  setD,
  projectId,
}: {
  d: DraftWidget
  setD: (w: DraftWidget) => void
  projectId: string
}) {
  const worksheetId = d.source_worksheet_id
  const catalog = useFieldCatalog(worksheetId ?? '')
  const fields = catalog.data?.fields.filter((f) => f.usable) ?? []
  const dims = fields.filter((f) => f.allowed_roles.includes('dimension') || f.role === 'dimension')
  const meas = fields.filter((f) => f.allowed_roles.includes('measure') || f.role === 'measure')
  const viz = d.visualization_type
  const src = d.source_definition
  const isRecords = src.type === 'records'
  const agg: Agg | null = src.type === 'aggregation' ? src : null
  const setAgg = (patch: Partial<Agg>) =>
    agg && setD({ ...d, source_definition: { ...agg, ...patch } })
  const dimField = agg?.dimension ? fields.find((f) => f.id === agg.dimension?.id) : undefined
  const canDrill = DRILL_VISUALIZATIONS.includes(viz) && agg !== null

  const changeWorksheet = (id: string) =>
    setD({
      ...d,
      source_worksheet_id: id,
      source_definition: isRecords ? { type: 'records', column_ids: [] } : emptyAggregation(viz),
    })

  return (
    <div className="space-y-4">
      <WorksheetPicker
        idPrefix="chart"
        projectId={projectId}
        value={worksheetId}
        onChange={changeWorksheet}
      />
      {worksheetId && catalog.isPending && (
        <p className="text-xs text-muted-foreground">Loading fields…</p>
      )}
      {worksheetId && catalog.isError && (
        <p role="alert" className="text-sm text-destructive">
          Could not load the worksheet's fields. It may have been deleted.
        </p>
      )}
      {worksheetId && catalog.data && (
        <>
          {agg && viz !== 'table' && (
            <div className="space-y-1.5">
              <Label>Visualization</Label>
              <VisualizationSelector
                idPrefix="cfg"
                worksheetId={worksheetId}
                purpose={purposeOf(viz)}
                dimension={agg.dimension}
                measures={agg.measures}
                value={viz}
                onChange={(v: Visualization) => setD(withVisualization(d, v))}
              />
              <p className="text-xs text-muted-foreground">
                Choices that do not fit the selected data are disabled, with the reason.
              </p>
            </div>
          )}
          {viz === 'table' && (
            <div className="space-y-1.5">
              <Label htmlFor="table-mode">Table type</Label>
              <Select
                id="table-mode"
                value={isRecords ? 'records' : 'summary'}
                onChange={(e) =>
                  setD({
                    ...d,
                    source_definition:
                      e.target.value === 'records'
                        ? { type: 'records', column_ids: [] }
                        : emptyAggregation('table'),
                  })
                }
              >
                <option value="summary">Summary (group by a category)</option>
                <option value="records">Detailed records</option>
              </Select>
              {isRecords && (
                <p className="text-xs text-muted-foreground">
                  A records table lists the original rows and is not affected by dashboard filters.
                </p>
              )}
            </div>
          )}

          {src.type === 'records' && (
            <fieldset className="space-y-1.5">
              <legend className="text-sm font-medium">Columns</legend>
              <ul className="grid gap-1 sm:grid-cols-2">
                {catalog.data.fields.map((f) => (
                  <li key={f.id}>
                    <label className="flex items-center gap-2 text-sm">
                      <input
                        type="checkbox"
                        aria-label={f.name}
                        checked={src.column_ids.includes(f.id)}
                        onChange={(e) =>
                          setD({
                            ...d,
                            source_definition: {
                              type: 'records',
                              column_ids: e.target.checked
                                ? [...src.column_ids, f.id]
                                : src.column_ids.filter((x) => x !== f.id),
                            },
                          })
                        }
                      />
                      {f.name}
                    </label>
                  </li>
                ))}
              </ul>
            </fieldset>
          )}

          {agg && (
            <>
              <div className="grid gap-3 sm:grid-cols-2">
                <div className="space-y-1.5">
                  <Label htmlFor="dim-select">
                    {viz === 'scatter' ? 'Label (one point per…)' : 'Dimension (categories)'}
                  </Label>
                  <Select
                    id="dim-select"
                    value={agg.dimension?.id ?? ''}
                    onChange={(e) => {
                      const f = fields.find((x) => x.id === e.target.value)
                      setAgg({
                        dimension: f ? col(f.id) : null,
                        date_grain: isDateField(f) ? (agg.date_grain ?? 'month') : null,
                        drill_path: [],
                      })
                    }}
                  >
                    <option value="">Select a field…</option>
                    {dims.map((f) => (
                      <option key={f.id} value={f.id}>
                        {f.name} ({f.data_type})
                      </option>
                    ))}
                  </Select>
                </div>
                {isDateField(dimField) && (
                  <div className="space-y-1.5">
                    <Label htmlFor="grain-select">Date grouping</Label>
                    <Select
                      id="grain-select"
                      value={agg.date_grain ?? 'month'}
                      onChange={(e) => setAgg({ date_grain: e.target.value })}
                    >
                      {GRAINS.map((g) => (
                        <option key={g} value={g}>
                          {g.replace('_', ' ')}
                        </option>
                      ))}
                    </Select>
                  </div>
                )}
              </div>

              <fieldset className="space-y-2">
                <legend className="text-sm font-medium">Measures</legend>
                {agg.measures.map((m, i) => (
                  <MeasureRow
                    key={i}
                    index={i}
                    m={m}
                    fields={meas}
                    onChange={(nm) =>
                      setAgg({ measures: agg.measures.map((x, j) => (j === i ? nm : x)) })
                    }
                    onRemove={() => setAgg({ measures: agg.measures.filter((_, j) => j !== i) })}
                  />
                ))}
                {agg.measures.length < (viz === 'scatter' ? 2 : MAX_MEASURES) && (
                  <Button
                    type="button"
                    variant="outline"
                    size="sm"
                    onClick={() =>
                      setAgg({
                        measures: [
                          ...agg.measures,
                          { aggregation: 'count', label: 'Count of records' },
                        ],
                      })
                    }
                  >
                    <Plus className="size-4" /> Add measure
                  </Button>
                )}
              </fieldset>

              <div className="grid gap-3 sm:grid-cols-3">
                <div className="space-y-1.5">
                  <Label htmlFor="sort-by">Sort by</Label>
                  <Select
                    id="sort-by"
                    value={agg.sort_by ?? 'value'}
                    onChange={(e) => setAgg({ sort_by: e.target.value as 'key' | 'value' })}
                  >
                    <option value="value">Value</option>
                    <option value="key">Category</option>
                  </Select>
                </div>
                <div className="space-y-1.5">
                  <Label htmlFor="sort-dir">Direction</Label>
                  <Select
                    id="sort-dir"
                    value={agg.sort_dir ?? 'desc'}
                    onChange={(e) => setAgg({ sort_dir: e.target.value as 'asc' | 'desc' })}
                  >
                    <option value="desc">Descending</option>
                    <option value="asc">Ascending</option>
                  </Select>
                </div>
                <div className="space-y-1.5">
                  <Label htmlFor="limit">Max categories</Label>
                  <input
                    id="limit"
                    type="number"
                    min={1}
                    max={1000}
                    value={agg.limit ?? 20}
                    onChange={(e) =>
                      setAgg({ limit: Math.min(1000, Math.max(1, Number(e.target.value) || 1)) })
                    }
                    className="flex h-9 w-full rounded-md border border-input bg-card px-3 text-sm shadow-card"
                  />
                </div>
              </div>

              {canDrill && agg.dimension && (
                <DrillPathEditor
                  agg={agg}
                  dims={dims.filter((f) => !isDateField(f))}
                  onChange={(p) => setAgg({ drill_path: p })}
                />
              )}
            </>
          )}
        </>
      )}
    </div>
  )
}

function MeasureRow({
  index,
  m,
  fields,
  onChange,
  onRemove,
}: {
  index: number
  m: MeasureSpec
  fields: CatalogField[]
  onChange: (m: MeasureSpec) => void
  onRemove: () => void
}) {
  const f = fields.find((x) => x.id === m.field?.id)
  const aggs = m.field ? (f?.aggregations.length ? f.aggregations : ['sum']) : ['count']
  return (
    <div className="grid grid-cols-[1fr_1fr_auto] items-end gap-2" data-testid="measure-row">
      <div className="space-y-1">
        <Label htmlFor={`m-field-${index}`} className="text-xs">
          Field
        </Label>
        <Select
          id={`m-field-${index}`}
          value={m.field?.id ?? 'records'}
          onChange={(e) => {
            if (e.target.value === 'records')
              onChange({ aggregation: 'count', label: 'Count of records' })
            else {
              const nf = fields.find((x) => x.id === e.target.value)
              const options = nf?.aggregations.length ? nf.aggregations : ['sum']
              onChange({
                field: col(e.target.value),
                aggregation: options.includes('sum') ? 'sum' : options[0]!,
              })
            }
          }}
        >
          <option value="records">Count of records</option>
          {fields.map((x) => (
            <option key={x.id} value={x.id}>
              {x.name}
            </option>
          ))}
        </Select>
      </div>
      <div className="space-y-1">
        <Label htmlFor={`m-agg-${index}`} className="text-xs">
          Aggregation
        </Label>
        <Select
          id={`m-agg-${index}`}
          value={m.aggregation}
          disabled={!m.field}
          onChange={(e) => onChange({ ...m, aggregation: e.target.value })}
        >
          {aggs.map((a) => (
            <option key={a} value={a}>
              {AGG_LABELS[a] ?? a}
            </option>
          ))}
        </Select>
      </div>
      <Button
        type="button"
        variant="ghost"
        size="icon"
        aria-label={`Remove measure ${index + 1}`}
        onClick={onRemove}
      >
        <Trash2 className="size-4" />
      </Button>
    </div>
  )
}

function DrillPathEditor({
  agg,
  dims,
  onChange,
}: {
  agg: Agg
  dims: { id: string; name: string }[]
  onChange: (path: FieldRef[]) => void
}) {
  const path = agg.drill_path ?? []
  const used = new Set([agg.dimension?.id, ...path.map((p) => p.id)])
  const name = (id: string) => dims.find((d) => d.id === id)?.name ?? id
  const move = (i: number, delta: -1 | 1) => {
    const next = [...path]
    const j = i + delta
    if (j < 0 || j >= next.length) return
    ;[next[i], next[j]] = [next[j]!, next[i]!]
    onChange(next)
  }
  return (
    <fieldset className="space-y-2 rounded-lg border p-3" data-testid="drill-config">
      <legend className="px-1 text-sm font-medium">
        Drill-down <Badge variant="outline">optional</Badge>
      </legend>
      <p className="text-xs text-muted-foreground">
        Define the levels people can drill into after the dimension. NexaBI never guesses
        hierarchies from field names.
      </p>
      <ol className="space-y-1 text-sm">
        <li className="text-muted-foreground">Level 1: {name(agg.dimension?.id ?? '')}</li>
        {path.map((p, i) => (
          <li key={p.id} className="flex items-center gap-1">
            <span className="flex-1">
              Level {i + 2}: {name(p.id)}
            </span>
            <Button
              type="button"
              variant="ghost"
              size="icon"
              aria-label={`Move ${name(p.id)} up`}
              disabled={i === 0}
              onClick={() => move(i, -1)}
            >
              <ArrowUp className="size-4" />
            </Button>
            <Button
              type="button"
              variant="ghost"
              size="icon"
              aria-label={`Move ${name(p.id)} down`}
              disabled={i === path.length - 1}
              onClick={() => move(i, 1)}
            >
              <ArrowDown className="size-4" />
            </Button>
            <Button
              type="button"
              variant="ghost"
              size="icon"
              aria-label={`Remove level ${name(p.id)}`}
              onClick={() => onChange(path.filter((_, j) => j !== i))}
            >
              <Trash2 className="size-4" />
            </Button>
          </li>
        ))}
      </ol>
      {path.length < MAX_DRILL_LEVELS && (
        <div className="space-y-1">
          <Label htmlFor="drill-add" className="text-xs">
            Add a level
          </Label>
          <Select
            id="drill-add"
            value=""
            onChange={(e) => e.target.value && onChange([...path, col(e.target.value)])}
          >
            <option value="">Select a field…</option>
            {dims
              .filter((f) => !used.has(f.id))
              .map((f) => (
                <option key={f.id} value={f.id}>
                  {f.name}
                </option>
              ))}
          </Select>
        </div>
      )}
    </fieldset>
  )
}
