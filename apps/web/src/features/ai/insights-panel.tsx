import { useState } from 'react'
import { BadgeCheck, Lightbulb, Loader2 } from 'lucide-react'
import { EmptyState } from '@/components/common/empty-state'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Label } from '@/components/ui/label'
import { Select } from '@/components/ui/select'
import { useInsights } from '@/features/ai/chat-api'
import type { InsightKind, InsightsResult } from '@/features/ai/chat-types'
import type { WorkspaceSelection } from '@/features/ai/workspace'
import { errorText } from '@/features/ai/workspace'
import { VIZ_LABELS } from '@/features/dashboards/types'

const KINDS: { value: InsightKind; label: string; hint: string }[] = [
  { value: 'summary', label: 'Summary', hint: 'Totals, averages and the top group.' },
  { value: 'trends', label: 'Trends', hint: 'How a measure moves month by month.' },
  { value: 'comparison', label: 'Comparison', hint: 'Latest period against the previous one.' },
  { value: 'data_quality', label: 'Data quality', hint: 'Missing values per column.' },
  { value: 'suggestions', label: 'Suggestions', hint: 'Questions and charts worth adding.' },
]

export interface SheetOption {
  id: string
  name: string
}

export function InsightsPanel({
  projectId,
  aiReady,
  sheets,
  onAsk,
}: WorkspaceSelection & { sheets: SheetOption[]; onAsk: (question: string) => void }) {
  const [kind, setKind] = useState<InsightKind>('summary')
  const [sheetId, setSheetId] = useState('')
  const [result, setResult] = useState<InsightsResult | null>(null)
  const [error, setError] = useState<string | null>(null)
  const run = useInsights()
  const worksheetId = sheetId || sheets[0]?.id || ''
  const current = KINDS.find((k) => k.value === kind)

  const go = () => {
    if (!projectId || !worksheetId) return
    setError(null)
    run.mutate(
      { project_id: projectId, worksheet_id: worksheetId, kind },
      { onSuccess: setResult, onError: (e) => setError(errorText(e)) },
    )
  }

  return (
    <div className="space-y-6">
      <Card>
        <CardHeader>
          <CardTitle>Insights</CardTitle>
          <CardDescription>
            Facts are calculated by the BI engine. AI wording is checked against them, and anything
            with a number it did not produce is removed.
          </CardDescription>
        </CardHeader>
        <CardContent className="grid gap-3 sm:grid-cols-3">
          <div className="space-y-1.5">
            <Label htmlFor="insight-kind">Type</Label>
            <Select
              id="insight-kind"
              value={kind}
              onChange={(e) => setKind(e.target.value as InsightKind)}
            >
              {KINDS.map((k) => (
                <option key={k.value} value={k.value}>
                  {k.label}
                </option>
              ))}
            </Select>
            <p className="text-xs text-muted-foreground">{current?.hint}</p>
          </div>
          <div className="space-y-1.5">
            <Label htmlFor="insight-sheet">Worksheet</Label>
            <Select
              id="insight-sheet"
              value={worksheetId}
              onChange={(e) => setSheetId(e.target.value)}
              disabled={sheets.length === 0}
            >
              {sheets.length === 0 && <option value="">Choose a data source first</option>}
              {sheets.map((s) => (
                <option key={s.id} value={s.id}>
                  {s.name}
                </option>
              ))}
            </Select>
          </div>
          <div className="flex items-end">
            <Button onClick={go} disabled={!aiReady || !worksheetId || run.isPending}>
              {run.isPending ? <Loader2 className="animate-spin" /> : <Lightbulb />} Get insights
            </Button>
          </div>
        </CardContent>
      </Card>

      {error && (
        <Card className="border-destructive/50 p-4 text-sm" role="alert">
          {error}
        </Card>
      )}

      {!result && !error && !run.isPending && (
        <EmptyState
          icon={Lightbulb}
          title="No insights yet"
          description="Choose a worksheet and a type. Each insight lists the verified figures it is based on."
        />
      )}

      {result && (
        <Card data-testid="insights-result">
          <CardHeader>
            <div className="flex flex-wrap items-center gap-2">
              <CardTitle>{result.headline || `${current?.label} insights`}</CardTitle>
              <Badge variant="outline">{result.worksheet}</Badge>
              {result.narrative_source === 'ai' && (
                <Badge variant="outline">AI wording (checked against the facts)</Badge>
              )}
            </div>
          </CardHeader>
          <CardContent className="space-y-5">
            {result.warnings.map((w) => (
              <p key={w} className="text-xs text-muted-foreground">
                {w}
              </p>
            ))}

            {result.facts.length > 0 && (
              <section aria-label="Verified facts" className="space-y-2">
                <h3 className="flex items-center gap-1.5 text-sm font-medium">
                  <BadgeCheck className="size-4 text-success" /> Verified facts
                </h3>
                <div className="overflow-auto rounded border">
                  <table className="w-full text-sm">
                    <tbody>
                      {result.facts.map((f) => (
                        <tr key={f.id} className="border-b last:border-0">
                          <td className="w-10 px-2 py-1.5 text-xs text-muted-foreground">{f.id}</td>
                          <td className="px-2 py-1.5">{f.label}</td>
                          <td className="px-2 py-1.5 font-medium tabular-nums">{f.value}</td>
                          <td className="px-2 py-1.5 text-xs text-muted-foreground">{f.detail}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </section>
            )}

            {result.findings.length > 0 && (
              <section aria-label="Findings" className="space-y-1">
                <h3 className="text-sm font-medium">Findings</h3>
                <ul className="list-disc space-y-1 pl-5 text-sm">
                  {result.findings.map((t) => (
                    <li key={t.text}>
                      {t.text}{' '}
                      {t.fact_ids.length > 0 && (
                        <span className="text-xs text-muted-foreground">
                          ({t.fact_ids.join(', ')})
                        </span>
                      )}
                    </li>
                  ))}
                </ul>
              </section>
            )}

            {result.interpretations.length > 0 && (
              <section aria-label="Possible interpretations" className="space-y-1">
                <h3 className="text-sm font-medium">
                  Possible interpretations <Badge variant="warning">not verified</Badge>
                </h3>
                <ul className="list-disc space-y-1 pl-5 text-sm">
                  {result.interpretations.map((t) => (
                    <li key={t.text}>{t.text}</li>
                  ))}
                </ul>
                <p className="text-xs text-muted-foreground">
                  These are ideas to check, not findings. The data alone does not show why figures
                  moved.
                </p>
              </section>
            )}

            {result.recommendations.length > 0 && (
              <section aria-label="Recommendations" className="space-y-1">
                <h3 className="text-sm font-medium">Recommendations</h3>
                <ul className="list-disc space-y-1 pl-5 text-sm">
                  {result.recommendations.map((r) => (
                    <li key={r}>{r}</li>
                  ))}
                </ul>
              </section>
            )}

            {result.suggested_questions.length > 0 && (
              <section aria-label="Suggested questions" className="space-y-2">
                <h3 className="text-sm font-medium">Questions to ask</h3>
                <div className="flex flex-wrap gap-2">
                  {result.suggested_questions.map((q) => (
                    <Button
                      key={q}
                      size="sm"
                      variant="outline"
                      className="h-auto py-1 text-left whitespace-normal"
                      onClick={() => onAsk(q)}
                    >
                      {q}
                    </Button>
                  ))}
                </div>
              </section>
            )}

            {result.suggested_widgets.length > 0 && (
              <section aria-label="Suggested charts" className="space-y-2">
                <h3 className="text-sm font-medium">Charts to consider</h3>
                <ul className="grid gap-2 sm:grid-cols-2">
                  {result.suggested_widgets.map((w) => (
                    <li key={w.id} className="rounded border p-2 text-sm">
                      <p className="font-medium">{w.title}</p>
                      <p className="text-xs text-muted-foreground">
                        {VIZ_LABELS[w.visualization_type]} · {w.summary}
                      </p>
                    </li>
                  ))}
                </ul>
                <p className="text-xs text-muted-foreground">
                  Ask for these in the Build tab to preview and save them with real numbers.
                </p>
              </section>
            )}

            {result.dropped_ai_items > 0 && (
              <p className="text-xs text-muted-foreground">
                {result.dropped_ai_items} AI statement(s) were removed because they used numbers or
                causes that the data does not support.
              </p>
            )}
          </CardContent>
        </Card>
      )}
    </div>
  )
}
