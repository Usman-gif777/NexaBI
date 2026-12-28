import { useState } from 'react'
import {
  AlertTriangle,
  CheckCircle2,
  HelpCircle,
  Info,
  Loader2,
  Sparkles,
  XCircle,
} from 'lucide-react'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { Label } from '@/components/ui/label'
import { Textarea } from '@/components/ui/textarea'
import { useProposeEdit } from '@/features/ai/edit-api'
import type { EditProposal } from '@/features/ai/edit-types'
import { errorText } from '@/features/ai/workspace'
import type { DocumentBody } from '@/features/dashboards/api'
import { WidgetContent, WidgetError } from '@/features/dashboards/widgets'
import { DEFAULT_NUMBER_FORMAT, VIZ_LABELS } from '@/features/dashboards/types'
import type { WidgetConfiguration, WidgetResult } from '@/features/dashboards/types'

const CFG: WidgetConfiguration = {
  show_legend: true,
  show_labels: false,
  show_tooltip: true,
  smooth: false,
  table_page_size: 5,
}
void DEFAULT_NUMBER_FORMAT

const EXAMPLES = [
  'Change the first chart to a donut',
  'Show only the top 5 categories',
  'Rename the chart to “Revenue by region”',
  'Add a page called Details',
]

function ChangedWidgets({ proposal }: { proposal: EditProposal }) {
  const byId = new Map(proposal.preview.map((r) => [r.widget_id, r]))
  const widgets = (proposal.document?.pages ?? [])
    .flatMap((p) => p.widgets)
    .filter((w) => proposal.changed_widget_ids.includes(w.id))
  if (widgets.length === 0) return null
  return (
    <div className="space-y-2" data-testid="edit-preview">
      <h3 className="text-sm font-medium">Preview of changed widgets</h3>
      <p className="text-xs text-muted-foreground">
        Values are calculated by the BI engine. The AI only chose what to show.
      </p>
      <div className="grid grid-cols-[minmax(0,1fr)] gap-3 md:grid-cols-2">
        {widgets.map((w) => {
          const result: WidgetResult | undefined = byId.get(w.id)
          const kpi = w.body.visualization_type === 'kpi'
          return (
            <div
              key={w.id}
              className="min-w-0 rounded-lg border p-3"
              data-testid="edit-preview-widget"
            >
              <p className="truncate text-sm font-medium">{w.body.title}</p>
              <p className="mb-2 text-xs text-muted-foreground">
                {VIZ_LABELS[w.body.visualization_type]}
              </p>
              <div className={kpi ? 'h-24' : 'h-52'}>
                {!result ? (
                  <p className="text-sm text-muted-foreground">No preview was calculated.</p>
                ) : result.status === 'error' || result.status === 'unavailable' ? (
                  <WidgetError result={result} />
                ) : (
                  <WidgetContent
                    model={{
                      id: w.id,
                      title: w.body.title,
                      description: '',
                      visualization_type: w.body.visualization_type,
                      configuration: { ...CFG, ...w.body.configuration },
                      source_worksheet_id: w.body.source_worksheet_id ?? null,
                    }}
                    result={result}
                  />
                )}
              </div>
            </div>
          )
        })}
      </div>
    </div>
  )
}

function Proposal({
  proposal,
  onAccept,
  onReject,
}: {
  proposal: EditProposal
  onAccept: () => void
  onReject: () => void
}) {
  const ok = proposal.document !== null
  const destructive = proposal.changes.some((c) => c.status === 'applied' && c.destructive)
  return (
    <div className="space-y-4" data-testid="edit-proposal">
      <p role="status" className="text-sm">
        {proposal.message}
      </p>
      {proposal.clarification_questions.length > 0 && (
        <div className="space-y-1 rounded-lg border bg-accent p-3" data-testid="edit-clarification">
          <p className="flex items-center gap-1.5 text-sm font-medium">
            <HelpCircle className="size-4" /> The assistant needs more detail
          </p>
          <ul className="list-disc pl-5 text-sm">
            {proposal.clarification_questions.map((q) => (
              <li key={q}>{q}</li>
            ))}
          </ul>
        </div>
      )}
      {proposal.changes.length > 0 && (
        <ul className="space-y-1.5" aria-label="Proposed changes">
          {proposal.changes.map((c) => (
            <li
              key={c.index}
              className="flex items-start gap-2 rounded-md border p-2 text-sm"
              data-testid={`edit-change-${c.status}`}
            >
              {c.status === 'applied' ? (
                <CheckCircle2 className="mt-0.5 size-4 shrink-0 text-success" />
              ) : (
                <XCircle className="mt-0.5 size-4 shrink-0 text-destructive" />
              )}
              <span className="min-w-0 flex-1">
                <span className="break-words">{c.description}</span>
                {c.reason && (
                  <span className="block text-xs text-muted-foreground">
                    Not applied: {c.reason}
                  </span>
                )}
              </span>
              {c.status === 'applied' && c.destructive && <Badge variant="warning">Removes</Badge>}
            </li>
          ))}
        </ul>
      )}
      {destructive && (
        <p
          role="alert"
          className="flex items-start gap-1.5 rounded-lg border border-warning/40 bg-warning/10 p-2 text-sm"
        >
          <AlertTriangle className="mt-0.5 size-4 shrink-0" /> This removes widgets, pages or
          filters from the draft. You can undo it until you save. KPI definitions and data are never
          deleted.
        </p>
      )}
      {[...proposal.assumptions, ...proposal.warnings, ...proposal.unsupported].map((t) => (
        <p key={t} className="flex items-start gap-1 text-xs text-muted-foreground">
          <Info className="mt-0.5 size-3 shrink-0" /> {t}
        </p>
      ))}
      {ok && <ChangedWidgets proposal={proposal} />}
      <div className="flex flex-wrap items-center justify-between gap-2 border-t pt-3">
        <p className="text-xs text-muted-foreground">
          {ok
            ? 'Accepting loads these changes into your draft. Nothing is saved until you press Save.'
            : 'Nothing was changed.'}
        </p>
        <div className="flex gap-2">
          <Button variant="ghost" onClick={onReject}>
            {ok ? 'Reject' : 'Close'}
          </Button>
          {ok && <Button onClick={onAccept}>Accept changes</Button>}
        </div>
      </div>
      {proposal.usage && (
        <p className="text-xs text-muted-foreground" data-testid="edit-usage">
          {proposal.usage.model} · {proposal.usage.prompt_tokens ?? '?'} in /{' '}
          {proposal.usage.completion_tokens ?? '?'} out
          {proposal.usage.estimated_cost_usd ? ` · est. $${proposal.usage.estimated_cost_usd}` : ''}
        </p>
      )}
    </div>
  )
}

/**
 * Describe a change in plain words. The server returns a proposal (validated and previewed by the BI engine);
 * the person accepts or rejects it. Accepting is one undoable draft change, and Save/publish stay as they were.
 */
export function AIEditPanel({
  dashboardId,
  getDocument,
  dirty,
  onAccept,
  onClose,
}: {
  dashboardId: string
  getDocument: () => DocumentBody
  dirty: boolean
  onAccept: (doc: DocumentBody) => void
  onClose: () => void
}) {
  const [text, setText] = useState('')
  const [conversation, setConversation] = useState<string | null>(null)
  const [proposal, setProposal] = useState<EditProposal | null>(null)
  const propose = useProposeEdit(dashboardId)

  const submit = () => {
    const instruction = text.trim()
    if (!instruction || propose.isPending) return
    setProposal(null)
    propose.mutate(
      { instruction, document: getDocument(), conversation_id: conversation },
      {
        onSuccess: (p) => {
          setProposal(p)
          if (p.conversation_id) setConversation(p.conversation_id)
        },
      },
    )
  }

  return (
    <Dialog open onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="max-h-[90vh] max-w-3xl overflow-y-auto">
        <DialogHeader>
          <DialogTitle className="flex items-center gap-2">
            <Sparkles className="size-4" /> Edit with AI
          </DialogTitle>
          <DialogDescription>
            Describe a change. The AI proposes it, you review it, and only then does it enter your
            draft. Column names and widget titles are sent to the AI provider; worksheet rows and
            values are not.
          </DialogDescription>
        </DialogHeader>
        {dirty && (
          <p className="rounded-lg border bg-accent px-3 py-2 text-xs">
            Your unsaved changes are included, so the proposal builds on what you see now.
          </p>
        )}
        <form
          className="space-y-2"
          onSubmit={(e) => {
            e.preventDefault()
            submit()
          }}
        >
          <Label htmlFor="ai-edit-text">What should change?</Label>
          <Textarea
            id="ai-edit-text"
            value={text}
            maxLength={1000}
            placeholder="For example: change the first chart to a donut"
            onChange={(e) => setText(e.target.value)}
          />
          <div className="flex flex-wrap gap-1.5">
            {EXAMPLES.map((ex) => (
              <button
                key={ex}
                type="button"
                className="rounded-full border px-2.5 py-1 text-xs hover:bg-accent"
                onClick={() => setText(ex)}
              >
                {ex}
              </button>
            ))}
          </div>
          <div className="flex justify-end">
            <Button type="submit" disabled={!text.trim() || propose.isPending}>
              {propose.isPending ? (
                <>
                  <Loader2 className="size-4 animate-spin" /> Preparing a proposal…
                </>
              ) : (
                'Propose changes'
              )}
            </Button>
          </div>
        </form>
        {propose.isError && (
          <p
            role="alert"
            className="rounded-lg border border-destructive/30 bg-destructive/5 p-3 text-sm"
          >
            {errorText(propose.error)} Your dashboard was not changed.
          </p>
        )}
        {proposal && (
          <Proposal
            proposal={proposal}
            onReject={() => {
              setProposal(null)
              if (!proposal.document) onClose()
            }}
            onAccept={() => proposal.document && onAccept(proposal.document)}
          />
        )}
      </DialogContent>
    </Dialog>
  )
}
