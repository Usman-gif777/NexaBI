import { Skeleton } from '@/components/ui/skeleton'
import { useWidgetPreviewQuery } from '@/features/dashboards/api'
import { WidgetContent, WidgetError } from '@/features/dashboards/widgets'
import type { WidgetBody, WidgetConfiguration } from '@/features/dashboards/types'

const DEFAULT_CFG: WidgetConfiguration = {
  show_legend: true,
  show_labels: false,
  show_tooltip: true,
  smooth: false,
  table_page_size: 5,
}

/** A real calculation of the proposed widget (Phase 3 engine), not sample data. */
export function VisualizationPreview({ projectId, body }: { projectId: string; body: WidgetBody }) {
  const q = useWidgetPreviewQuery(projectId, body)
  return (
    <div className="h-56 rounded-lg border bg-card p-2" data-testid="viz-preview">
      {q.isPending && <Skeleton className="h-full" aria-label="Loading preview" />}
      {q.isError && (
        <p role="alert" className="p-2 text-sm text-destructive">
          Preview unavailable: {q.error instanceof Error ? q.error.message : 'unknown error'}
        </p>
      )}
      {q.data &&
        (q.data.status === 'error' || q.data.status === 'unavailable' ? (
          <WidgetError result={q.data} />
        ) : body.visualization_type === 'table' && q.data.table ? (
          <PreviewTable table={q.data.table} />
        ) : (
          <WidgetContent
            model={{
              id: 'preview',
              title: body.title,
              description: '',
              visualization_type: body.visualization_type,
              configuration: { ...DEFAULT_CFG, ...body.configuration },
              source_worksheet_id: null,
            }}
            result={q.data}
          />
        ))}
    </div>
  )
}

function PreviewTable({
  table,
}: {
  table: NonNullable<ReturnType<typeof useWidgetPreviewQuery>['data']>['table']
}) {
  if (!table) return null
  return (
    <div className="h-full overflow-auto text-xs">
      <table className="w-full">
        <thead>
          <tr>
            {table.columns.map((c) => (
              <th key={c.key} className="p-1 text-left font-medium">
                {c.label}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {table.rows.slice(0, 5).map((r, i) => (
            <tr key={i}>
              {r.map((c, j) => (
                <td key={j} className="p-1 tabular-nums">
                  {c ?? '—'}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
      <p className="p-1 text-muted-foreground">
        {table.total_rows} rows in total · first {Math.min(5, table.rows.length)} shown
      </p>
    </div>
  )
}
