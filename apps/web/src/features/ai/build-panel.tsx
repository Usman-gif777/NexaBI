import { useEffect, useRef, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import {
  AlertTriangle,
  Bot,
  CheckCircle2,
  Loader2,
  RotateCcw,
  Send,
  Sparkles,
  X,
} from 'lucide-react'
import { EmptyState } from '@/components/common/empty-state'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Textarea } from '@/components/ui/textarea'
import { useApplyDraft, useGenerateDashboard } from '@/features/ai/dashboard-api'
import type { GenerationResult } from '@/features/ai/dashboard-types'
import { DraftPreview } from '@/features/ai/draft-preview'
import type { WorkspaceSelection } from '@/features/ai/workspace'
import { errorText } from '@/features/ai/workspace'
import { toast } from '@/lib/toast-store'

const EXAMPLE_PROMPTS = [
  'Create a dashboard that shows totals and a breakdown by category.',
  'Show a monthly trend of my main measure.',
  'Compare performance across regions.',
  'List the top 10 items by value in a table.',
]

type Turn =
  | { id: number; role: 'user'; text: string }
  | { id: number; role: 'assistant'; text: string; result?: GenerationResult; error?: boolean }

export function BuildPanel({
  projectId,
  dataSourceId,
  worksheetIds,
  aiReady,
  noProjects,
}: WorkspaceSelection) {
  const navigate = useNavigate()
  const [text, setText] = useState('')
  const [turns, setTurns] = useState<Turn[]>([])
  const [conversationId, setConversationId] = useState<string | null>(null)
  const [draftResult, setDraftResult] = useState<GenerationResult | null>(null)
  const [dropInvalid, setDropInvalid] = useState(false)
  const [lastRequest, setLastRequest] = useState('')
  const [saved, setSaved] = useState<{ id: string; name: string; notes: string[] } | null>(null)
  const nextId = useRef(1)
  const endRef = useRef<HTMLDivElement>(null)
  const generate = useGenerateDashboard()
  const apply = useApplyDraft()

  useEffect(() => {
    endRef.current?.scrollIntoView?.({ block: 'nearest' })
  }, [turns.length, generate.isPending])

  const reset = () => {
    setTurns([])
    setConversationId(null)
    setDraftResult(null)
    setSaved(null)
    setDropInvalid(false)
    setLastRequest('')
  }

  const send = (request: string) => {
    const q = request.trim()
    if (!q || !projectId || generate.isPending) return
    setLastRequest(q)
    setSaved(null)
    setTurns((t) => [...t, { id: nextId.current++, role: 'user', text: q }])
    setText('')
    generate.mutate(
      {
        project_id: projectId,
        data_source_id: dataSourceId || null,
        worksheet_ids: worksheetIds,
        request: q,
        conversation_id: conversationId,
      },
      {
        onSuccess: (r) => {
          setConversationId(r.conversation_id ?? conversationId)
          setTurns((t) => [
            ...t,
            { id: nextId.current++, role: 'assistant', text: r.message, result: r },
          ])
          if (r.draft) {
            setDraftResult(r)
            setDropInvalid(false)
          }
        },
        onError: (e) =>
          setTurns((t) => [
            ...t,
            { id: nextId.current++, role: 'assistant', text: errorText(e), error: true },
          ]),
      },
    )
  }

  const draft = draftResult?.draft ?? null
  const errorIssues = (draftResult?.issues ?? []).filter((i) => i.severity === 'error')
  const partial = draftResult?.status === 'partial' || errorIssues.length > 0
  const canSave = Boolean(draft) && (!partial || dropInvalid) && !apply.isPending

  const save = (openInBuilder: boolean) => {
    if (!draft) return
    apply.mutate(
      { draft, drop_invalid_widgets: dropInvalid, conversation_id: conversationId },
      {
        onSuccess: (r) => {
          toast.success('Saved as a new draft dashboard.')
          if (openInBuilder) navigate(`/dashboards/${r.dashboard_id}`)
          else {
            setSaved({ id: r.dashboard_id, name: r.name, notes: r.warnings })
            setDraftResult(null)
          }
        },
        onError: (e) => toast.error(errorText(e)),
      },
    )
  }

  return (
    <>
      <div className="grid grid-cols-[minmax(0,1fr)] gap-6 lg:grid-cols-3">
        <Card className="flex min-h-[28rem] min-w-0 flex-col lg:col-span-2">
          <div
            className="flex flex-1 flex-col gap-3 overflow-y-auto p-4"
            aria-label="Conversation"
            aria-live="polite"
          >
            {turns.length === 0 ? (
              <EmptyState
                icon={Sparkles}
                title="Start with a description"
                description={
                  noProjects
                    ? 'Create a project and upload a workbook first. AI builds from your own data only.'
                    : 'Pick a project and data source, then describe the dashboard. You will review a real preview before anything is saved.'
                }
              />
            ) : (
              turns.map((t) =>
                t.role === 'user' ? (
                  <div
                    key={t.id}
                    className="ml-auto max-w-[85%] rounded-lg bg-primary px-3 py-2 text-sm text-primary-foreground"
                  >
                    {t.text}
                  </div>
                ) : (
                  <div key={t.id} className="flex max-w-[92%] gap-2">
                    <Bot className="mt-1 size-4 shrink-0 text-muted-foreground" />
                    <div
                      className={`space-y-2 rounded-lg border px-3 py-2 text-sm ${t.error ? 'border-destructive/50' : ''}`}
                      role={t.error ? 'alert' : undefined}
                    >
                      <p>{t.text}</p>
                      {t.result && t.result.clarification_questions.length > 0 && (
                        <div>
                          <p className="font-medium">I need to know:</p>
                          <ul className="list-disc space-y-1 pl-5">
                            {t.result.clarification_questions.map((q) => (
                              <li key={q}>{q}</li>
                            ))}
                          </ul>
                          <p className="mt-1 text-xs text-muted-foreground">
                            Answer in the box below. Nothing is guessed.
                          </p>
                        </div>
                      )}
                      {t.result && t.result.assumptions.length > 0 && (
                        <div>
                          <p className="font-medium">Assumptions</p>
                          <ul className="list-disc pl-5 text-muted-foreground">
                            {t.result.assumptions.map((a) => (
                              <li key={a}>{a}</li>
                            ))}
                          </ul>
                        </div>
                      )}
                      {t.result && t.result.unsupported.length > 0 && (
                        <div>
                          <p className="font-medium">Not supported</p>
                          <ul className="list-disc pl-5 text-muted-foreground">
                            {t.result.unsupported.map((a) => (
                              <li key={a}>{a}</li>
                            ))}
                          </ul>
                        </div>
                      )}
                      {t.error && (
                        <Button
                          size="sm"
                          variant="outline"
                          onClick={() => send(lastRequest)}
                          disabled={generate.isPending}
                        >
                          <RotateCcw /> Retry
                        </Button>
                      )}
                    </div>
                  </div>
                ),
              )
            )}
            {generate.isPending && (
              <p className="flex items-center gap-2 text-sm text-muted-foreground" role="status">
                <Loader2 className="size-4 animate-spin" /> Building your dashboard…
              </p>
            )}
            <div ref={endRef} />
          </div>

          <form
            onSubmit={(e) => {
              e.preventDefault()
              send(text)
            }}
            className="flex flex-col gap-2 border-t p-4 sm:flex-row sm:items-end"
            aria-label="Message composer"
          >
            <Textarea
              value={text}
              onChange={(e) => setText(e.target.value)}
              placeholder={
                projectId ? 'Describe the dashboard you want to build…' : 'Select a project first'
              }
              aria-label="Message"
              rows={2}
              maxLength={2000}
              className="resize-none"
              disabled={!aiReady || !projectId}
              onKeyDown={(e) => {
                if (e.key === 'Enter' && (e.metaKey || e.ctrlKey)) {
                  e.preventDefault()
                  send(text)
                }
              }}
            />
            <Button
              type="submit"
              disabled={!aiReady || !projectId || !text.trim() || generate.isPending}
            >
              <Send /> Generate
            </Button>
          </form>
        </Card>

        <div className="min-w-0 space-y-4">
          <Card>
            <CardHeader>
              <CardTitle>Example prompts</CardTitle>
              <CardDescription>Select one to fill the message box.</CardDescription>
            </CardHeader>
            <CardContent className="flex flex-col gap-2">
              {EXAMPLE_PROMPTS.map((prompt) => (
                <Button
                  key={prompt}
                  variant="outline"
                  className="h-auto justify-start py-2 text-left whitespace-normal"
                  onClick={() => setText(prompt)}
                >
                  {prompt}
                </Button>
              ))}
              {turns.length > 0 && (
                <Button variant="ghost" size="sm" onClick={() => reset()}>
                  <X /> Clear conversation
                </Button>
              )}
            </CardContent>
          </Card>
        </div>
      </div>

      {saved && (
        <Card className="mt-6 flex items-center gap-3 p-4 text-sm" role="status">
          <CheckCircle2 className="size-5 text-success" />
          <p className="flex-1">
            Saved <strong>{saved.name}</strong> as a new draft. It is not published.
          </p>
          <Button asChild size="sm">
            <Link to={`/dashboards/${saved.id}`}>Open in builder</Link>
          </Button>
        </Card>
      )}

      {draft && draftResult && (
        <Card className="mt-6 min-w-0" data-testid="ai-draft">
          <CardHeader>
            <div className="flex flex-wrap items-start justify-between gap-2">
              <div>
                <CardTitle>{draft.title}</CardTitle>
                <CardDescription>
                  {draft.description ||
                    'Preview calculated by the BI engine. Nothing is saved yet.'}
                </CardDescription>
              </div>
              <div className="flex flex-wrap gap-1.5">
                <Badge variant={partial ? 'warning' : 'success'}>
                  {partial ? 'Partly valid' : 'Valid'}
                </Badge>
                {draftResult.usage && (
                  <Badge variant="outline" className="whitespace-normal">
                    {draftResult.usage.model}
                    {draftResult.usage.estimated_cost_usd
                      ? ` · ~$${Number(draftResult.usage.estimated_cost_usd).toFixed(4)} est.`
                      : ''}
                  </Badge>
                )}
                {draftResult.context && (
                  <Badge variant="outline" className="whitespace-normal">
                    {draftResult.context.columns_sent} columns sent · names only
                  </Badge>
                )}
              </div>
            </div>
          </CardHeader>
          <CardContent className="space-y-4">
            {draftResult.context?.warnings.map((w) => (
              <p key={w} className="text-xs text-muted-foreground">
                {w}
              </p>
            ))}
            {draftResult.warnings.map((w) => (
              <p key={w} className="text-xs text-muted-foreground">
                {w}
              </p>
            ))}
            {draftResult.issues.length > 0 && (
              <div className="rounded-md border border-warning/50 p-3 text-sm" role="alert">
                <p className="flex items-center gap-1.5 font-medium">
                  <AlertTriangle className="size-4" /> {draftResult.issues.length} issue
                  {draftResult.issues.length === 1 ? '' : 's'} found. Nothing was silently
                  substituted.
                </p>
                <ul className="mt-1 list-disc space-y-0.5 pl-5">
                  {draftResult.issues.map((i, n) => (
                    <li key={n}>
                      {i.widget_title ? `${i.widget_title}: ` : ''}
                      {i.message}
                    </li>
                  ))}
                </ul>
                {errorIssues.length > 0 && (
                  <label className="mt-2 flex items-center gap-2">
                    <input
                      type="checkbox"
                      checked={dropInvalid}
                      onChange={(e) => setDropInvalid(e.target.checked)}
                    />
                    Leave out the widgets that failed and save the rest
                  </label>
                )}
              </div>
            )}
            <DraftPreview draft={draft} preview={draftResult.preview} issues={draftResult.issues} />
            <div className="flex flex-wrap gap-2 border-t pt-4">
              <Button onClick={() => save(true)} disabled={!canSave}>
                {apply.isPending && <Loader2 className="animate-spin" />} Save &amp; open in builder
              </Button>
              <Button variant="outline" onClick={() => save(false)} disabled={!canSave}>
                Save as new dashboard
              </Button>
              <Button
                variant="outline"
                onClick={() => send(lastRequest)}
                disabled={!lastRequest || generate.isPending || !aiReady}
              >
                <RotateCcw /> Regenerate
              </Button>
              <Button
                variant="ghost"
                onClick={() => {
                  setDraftResult(null)
                  setDropInvalid(false)
                }}
              >
                Cancel
              </Button>
            </div>
            <p className="text-xs text-muted-foreground">
              Saving creates a new draft dashboard. It never overwrites an existing one and is never
              published automatically.
            </p>
          </CardContent>
        </Card>
      )}
    </>
  )
}
