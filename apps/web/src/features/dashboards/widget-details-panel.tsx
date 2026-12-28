import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { VIZ_LABELS, type WidgetResult } from '@/features/dashboards/types'
import { formatDateTime } from '@/lib/utils'

/**
 * Where a widget's numbers come from: source, formula, counts, applied filters and warnings.
 * Rendered straight from the calculated result, so it also works for widgets that are not saved yet.
 */
export function WidgetDetailsPanel({
  result,
  onClose,
}: {
  result: WidgetResult | null
  onClose: () => void
}) {
  const t = result
  const filters = t?.applied_filters ?? []
  return (
    <Dialog open={t !== null} onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="top-0 right-0 left-auto h-dvh max-h-dvh w-full max-w-md translate-x-0 translate-y-0 overflow-y-auto rounded-none">
        <DialogHeader>
          <DialogTitle>{t?.title ?? 'Widget details'}</DialogTitle>
          <DialogDescription>
            {t ? VIZ_LABELS[t.visualization_type] : 'Source, calculation and warnings'}
          </DialogDescription>
        </DialogHeader>
        {t && (
          <div className="space-y-4 text-sm" data-testid="widget-details">
            <Section title="Source">
              {t.source.available ? (
                <dl className="grid grid-cols-[7rem_1fr] gap-y-1">
                  <dt className="text-muted-foreground">Worksheet</dt>
                  <dd>{t.source.worksheet_name}</dd>
                  <dt className="text-muted-foreground">File</dt>
                  <dd className="break-all">{t.source.data_source_filename}</dd>
                </dl>
              ) : (
                <p className="text-destructive">
                  {t.source.reason ?? 'The source is unavailable.'}
                </p>
              )}
            </Section>
            <Section title="Status">
              <p>
                {t.status} · calculated {formatDateTime(t.calculated_at)}
              </p>
            </Section>
            {filters.length > 0 && (
              <Section title="Filters">
                <ul className="space-y-1">
                  {filters.map((f, i) => (
                    <li key={i}>
                      {f.applied ? (
                        <span>
                          <b>Applied:</b> {f.description}
                        </span>
                      ) : (
                        <span className="text-muted-foreground">
                          Not applied{f.description ? ` (${f.description})` : ''}: {f.reason}
                        </span>
                      )}
                    </li>
                  ))}
                </ul>
              </Section>
            )}
            {t.drill && (
              <Section title="Drill-down">
                <p>
                  Level {t.drill.level + 1} of {t.drill.levels.length}: {t.drill.levels.join(' › ')}
                </p>
              </Section>
            )}
            {t.calculations.map((c, i) => (
              <Section key={i} title={`Calculation: ${c.label}`}>
                <p className="font-mono text-xs break-words">{c.formula}</p>
                {c.counts && (
                  <dl className="mt-2 grid grid-cols-[1fr_auto] gap-y-1 tabular-nums">
                    <dt className="text-muted-foreground">Total records</dt>
                    <dd>{c.counts.total_records}</dd>
                    <dt className="text-muted-foreground">Records in scope</dt>
                    <dd>{c.counts.records_in_scope}</dd>
                    <dt className="text-muted-foreground">Filtered out</dt>
                    <dd>{c.counts.filtered_out}</dd>
                    <dt className="text-muted-foreground">With a value</dt>
                    <dd>{c.counts.records_with_value}</dd>
                    <dt className="text-muted-foreground">Excluded (empty/invalid)</dt>
                    <dd>{c.counts.records_excluded}</dd>
                  </dl>
                )}
                {c.trace && (
                  <p className="mt-2 text-xs text-muted-foreground">
                    Fields: {c.trace.source_fields.map((f) => f.name).join(', ') || 'none'}
                    {c.trace.filters.description ? ` · Filter: ${c.trace.filters.description}` : ''}
                    <br />
                    Engine {c.trace.engine_version} · {c.trace.rounding}
                  </p>
                )}
              </Section>
            ))}
            <Section title="Warnings">
              {t.warnings.length === 0 ? (
                <p className="text-muted-foreground">No warnings.</p>
              ) : (
                <ul className="list-disc space-y-1 pl-5">
                  {t.warnings.map((w, i) => (
                    <li key={i}>{w.message}</li>
                  ))}
                </ul>
              )}
            </Section>
          </div>
        )}
      </DialogContent>
    </Dialog>
  )
}

function Section({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <section>
      <h4 className="mb-1 text-xs font-semibold tracking-wide text-muted-foreground uppercase">
        {title}
      </h4>
      {children}
    </section>
  )
}
