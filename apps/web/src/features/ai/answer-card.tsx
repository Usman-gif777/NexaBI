import { BadgeCheck, Info } from 'lucide-react'
import { Badge } from '@/components/ui/badge'
import type { Explanation, VerifiedAnswer } from '@/features/ai/chat-types'

function Fact({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className="min-w-0">
      <dt className="text-xs text-muted-foreground">{label}</dt>
      <dd className="text-sm break-words">{children}</dd>
    </div>
  )
}

/** The checkable part of an answer: what was asked of the BI engine and what it returned. */
export function AnswerCard({
  answer,
  explanation,
}: {
  answer: VerifiedAnswer
  explanation: Explanation | null
}) {
  const cmp = answer.comparison
  return (
    <div className="space-y-3 rounded-md border bg-muted/30 p-3" data-testid="verified-answer">
      <div className="flex flex-wrap items-center gap-1.5">
        <Badge variant="success" className="whitespace-normal">
          <BadgeCheck className="size-3" /> Verified by the BI engine
        </Badge>
        {explanation && (
          <Badge variant="outline" className="whitespace-normal">
            {explanation.source === 'ai' ? 'Wording by AI (numbers checked)' : 'Standard wording'}
          </Badge>
        )}
      </div>

      {answer.rows.length === 0 && (
        <p
          className="text-2xl font-semibold"
          aria-label={`${answer.metric}: ${answer.display ?? 'no value'}`}
        >
          {answer.display ?? 'No value'}
        </p>
      )}
      {cmp && (
        <p className="text-sm">
          {cmp.current_label}: <strong>{cmp.current_display}</strong> · {cmp.previous_label}:{' '}
          <strong>{cmp.previous_display}</strong> · change <strong>{cmp.difference_display}</strong>{' '}
          ({cmp.percentage_change_display})
        </p>
      )}
      {answer.rows.length > 0 && (
        <div className="max-h-64 overflow-auto rounded border bg-background">
          <table className="w-full text-sm">
            <thead className="sticky top-0 bg-muted text-left text-xs text-muted-foreground">
              <tr>
                <th className="px-2 py-1 font-medium">{answer.dimension ?? 'Period'}</th>
                <th className="px-2 py-1 text-right font-medium">{answer.metric}</th>
                <th className="px-2 py-1 text-right font-medium">Records</th>
              </tr>
            </thead>
            <tbody>
              {answer.rows.map((r, i) => (
                <tr key={`${r.label}-${i}`} className="border-t">
                  <td className="px-2 py-1">{r.is_empty ? '(empty)' : r.label}</td>
                  <td className="px-2 py-1 text-right tabular-nums">{r.display ?? 'no value'}</td>
                  <td className="px-2 py-1 text-right tabular-nums">{r.records ?? ''}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {answer.groups_truncated && (
        <p className="text-xs text-muted-foreground">
          Showing {answer.rows.length} of {answer.total_groups} groups.
        </p>
      )}

      <dl className="grid grid-cols-2 gap-x-4 gap-y-2 sm:grid-cols-3">
        <Fact label="Metric">{answer.metric}</Fact>
        <Fact label="Worksheet">{answer.worksheet}</Fact>
        {answer.dimension && <Fact label="Grouped by">{answer.dimension}</Fact>}
        <Fact label="Filters">{answer.filters.length ? answer.filters.join('; ') : 'None'}</Fact>
        {answer.period && <Fact label="Period">{answer.period}</Fact>}
        <Fact label="Records">
          {answer.records_in_scope.toLocaleString()} in scope of{' '}
          {answer.records_total.toLocaleString()}
          {answer.records_excluded > 0 &&
            `, ${answer.records_excluded.toLocaleString()} without a value`}
        </Fact>
      </dl>
      <p className="text-xs text-muted-foreground">{answer.definition}</p>
      {[answer.missing_note, ...answer.warnings].filter(Boolean).map((w) => (
        <p key={w} className="flex items-start gap-1 text-xs text-muted-foreground">
          <Info className="mt-0.5 size-3 shrink-0" /> {w}
        </p>
      ))}
    </div>
  )
}
