import { useState } from 'react'
import { AlertTriangle, Info } from 'lucide-react'
import { Badge } from '@/components/ui/badge'
import { Card } from '@/components/ui/card'
import { TabList } from '@/components/ui/tabs'
import type { AIIssue, DashboardDraft, ProposedWidget } from '@/features/ai/dashboard-types'
import { WidgetContent, WidgetError } from '@/features/dashboards/widgets'
import type { WidgetConfiguration, WidgetResult } from '@/features/dashboards/types'
import { VIZ_LABELS } from '@/features/dashboards/types'

const DEFAULT_CFG: WidgetConfiguration = {
  show_legend: true,
  show_labels: false,
  show_tooltip: true,
  smooth: false,
  table_page_size: 5,
}

function PreviewWidget({
  widget,
  result,
  issues,
}: {
  widget: ProposedWidget
  result: WidgetResult | undefined
  issues: AIIssue[]
}) {
  const failed = issues.some((i) => i.severity === 'error')
  return (
    <Card
      className={`flex min-w-0 flex-col gap-2 self-start p-3 ${widget.visualization_type === 'kpi' ? '' : 'md:col-span-2'}`}
      data-testid="draft-widget"
    >
      <div className="flex items-start justify-between gap-2">
        <div className="min-w-0">
          <p className="truncate text-sm font-medium">{widget.title}</p>
          <p className="text-xs text-muted-foreground">{VIZ_LABELS[widget.visualization_type]}</p>
        </div>
        {failed && <Badge variant="warning">Needs attention</Badge>}
      </div>
      <div className={widget.visualization_type === 'kpi' ? 'h-24 shrink-0' : 'h-60'}>
        {failed ? (
          <p role="alert" className="flex items-center gap-1.5 text-sm text-destructive">
            <AlertTriangle className="size-4" /> This widget is not valid and cannot be calculated.
          </p>
        ) : !result ? (
          <p className="text-sm text-muted-foreground">No preview was calculated.</p>
        ) : result.status === 'error' || result.status === 'unavailable' ? (
          <WidgetError result={result} />
        ) : (
          <WidgetContent
            model={{
              id: widget.id,
              title: widget.title,
              description: '',
              visualization_type: widget.visualization_type,
              configuration: { ...DEFAULT_CFG, ...(widget.body?.configuration ?? {}) },
              source_worksheet_id: widget.worksheet_id,
            }}
            result={result}
          />
        )}
      </div>
      {widget.summary && <p className="text-xs text-muted-foreground">{widget.summary}</p>}
      {widget.notes.map((n) => (
        <p key={n} className="flex items-start gap-1 text-xs text-muted-foreground">
          <Info className="mt-0.5 size-3 shrink-0" /> {n}
        </p>
      ))}
    </Card>
  )
}

/** Values come from the BI engine (the server's preview); the AI only chose what to show. */
export function DraftPreview({
  draft,
  preview,
  issues,
}: {
  draft: DashboardDraft
  preview: WidgetResult[]
  issues: AIIssue[]
}) {
  const [page, setPage] = useState(0)
  const pageIndex = Math.min(page, draft.pages.length - 1)
  const current = draft.pages[pageIndex]
  if (!current) return null
  const byId = new Map(preview.map((r) => [r.widget_id, r]))
  return (
    <div className="space-y-3" data-testid="draft-preview">
      {draft.pages.length > 1 && (
        <TabList
          label="Dashboard pages"
          value={String(page)}
          onChange={(v) => setPage(Number(v))}
          tabs={draft.pages.map((p, i) => ({ value: String(i), label: p.name }))}
        />
      )}
      {current.description && (
        <p className="text-sm text-muted-foreground">{current.description}</p>
      )}
      <div className="grid grid-cols-[minmax(0,1fr)] gap-3 md:grid-cols-4">
        {current.widgets.map((w, wi) => (
          <PreviewWidget
            key={w.id}
            widget={w}
            result={byId.get(w.id)}
            issues={issues.filter((i) => i.page_index === pageIndex && i.widget_index === wi)}
          />
        ))}
      </div>
    </div>
  )
}
