import { useEffect, useRef, useState } from 'react'
import { Bot, Loader2, MessageSquare, RotateCcw, Send, Trash2 } from 'lucide-react'
import { EmptyState } from '@/components/common/empty-state'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Select } from '@/components/ui/select'
import { Textarea } from '@/components/ui/textarea'
import { AnswerCard } from '@/features/ai/answer-card'
import {
  useAsk,
  useOpenConversation,
  useConversations,
  useDeleteConversation,
} from '@/features/ai/chat-api'
import type { ChatResult } from '@/features/ai/chat-types'
import type { WorkspaceSelection } from '@/features/ai/workspace'
import { errorText } from '@/features/ai/workspace'
import { toast } from '@/lib/toast-store'

const EXAMPLES = [
  'What is the total of my main measure?',
  'Which category has the highest value?',
  'Show the monthly trend.',
  'Now show only one region.',
]

type Turn =
  | { id: number; role: 'user'; text: string }
  | {
      id: number
      role: 'assistant'
      text: string
      result?: ChatResult
      error?: boolean
      restored?: boolean
    }

export function ChatPanel({
  projectId,
  dataSourceId,
  worksheetIds,
  aiReady,
  noProjects,
  initialText,
}: WorkspaceSelection & { initialText: string }) {
  const [text, setText] = useState(initialText)
  const [turns, setTurns] = useState<Turn[]>([])
  const [conversationId, setConversationId] = useState<string | null>(null)
  const [last, setLast] = useState('')
  const nextId = useRef(1)
  const endRef = useRef<HTMLDivElement>(null)
  const ask = useAsk()
  const history = useConversations(projectId, 'chat')
  const openConversation = useOpenConversation()
  const remove = useDeleteConversation()

  useEffect(() => {
    endRef.current?.scrollIntoView?.({ block: 'nearest' })
  }, [turns.length, ask.isPending])

  const lastResult = [...turns].reverse().find((t) => t.role === 'assistant' && t.result)
  const suggestions =
    lastResult && lastResult.role === 'assistant'
      ? (lastResult.result?.suggested_questions ?? [])
      : []

  const send = (question: string) => {
    const q = question.trim()
    if (!q || !projectId || ask.isPending) return
    setLast(q)
    setTurns((t) => [...t, { id: nextId.current++, role: 'user', text: q }])
    setText('')
    ask.mutate(
      {
        project_id: projectId,
        question: q,
        conversation_id: conversationId,
        data_source_id: dataSourceId || null,
        worksheet_ids: worksheetIds,
      },
      {
        onSuccess: (r) => {
          setConversationId(r.conversation_id ?? conversationId)
          setTurns((t) => [
            ...t,
            { id: nextId.current++, role: 'assistant', text: r.message, result: r },
          ])
        },
        onError: (e) =>
          setTurns((t) => [
            ...t,
            { id: nextId.current++, role: 'assistant', text: errorText(e), error: true },
          ]),
      },
    )
  }

  const clear = () => {
    setTurns([])
    setConversationId(null)
  }

  return (
    <div className="grid grid-cols-[minmax(0,1fr)] gap-6 lg:grid-cols-3">
      <Card className="flex min-h-[28rem] min-w-0 flex-col lg:col-span-2">
        <div
          className="flex flex-1 flex-col gap-3 overflow-y-auto p-4"
          aria-label="Conversation"
          aria-live="polite"
        >
          {turns.length === 0 ? (
            <EmptyState
              icon={MessageSquare}
              title="Ask a question about your data"
              description={
                noProjects
                  ? 'Create a project and upload a workbook first.'
                  : 'The AI turns your question into a calculation request. NexaBI runs it on your data and shows the exact definition, so you can check every answer.'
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
                <div key={t.id} className="flex max-w-full gap-2 sm:max-w-[95%]">
                  <Bot className="mt-1 hidden size-4 shrink-0 text-muted-foreground sm:block" />
                  <div
                    className={`min-w-0 flex-1 space-y-2 rounded-lg border px-3 py-2 text-sm ${t.error ? 'border-destructive/50' : ''}`}
                    role={t.error ? 'alert' : undefined}
                  >
                    <p>{t.text}</p>
                    {t.result?.explanation?.notes.map((n) => (
                      <p key={n} className="text-xs text-muted-foreground">
                        {n}
                      </p>
                    ))}
                    {t.result?.answer && (
                      <AnswerCard answer={t.result.answer} explanation={t.result.explanation} />
                    )}
                    {t.result && t.result.clarification_questions.length > 0 && (
                      <ul className="list-disc space-y-1 pl-5">
                        {t.result.clarification_questions.map((q) => (
                          <li key={q}>{q}</li>
                        ))}
                      </ul>
                    )}
                    {t.result?.status === 'unsupported' && (
                      <p className="text-xs text-muted-foreground">
                        Nothing was calculated, and nothing was substituted.
                      </p>
                    )}
                    {t.restored && (
                      <p className="text-xs text-muted-foreground">
                        Calculated figures are not stored. Ask again to see the verified answer.
                      </p>
                    )}
                    {t.error && (
                      <Button
                        size="sm"
                        variant="outline"
                        onClick={() => send(last)}
                        disabled={ask.isPending}
                      >
                        <RotateCcw /> Retry
                      </Button>
                    )}
                  </div>
                </div>
              ),
            )
          )}
          {ask.isPending && (
            <p className="flex items-center gap-2 text-sm text-muted-foreground" role="status">
              <Loader2 className="size-4 animate-spin" /> Working it out…
            </p>
          )}
          <div ref={endRef} />
        </div>

        {suggestions.length > 0 && !ask.isPending && (
          <div className="flex flex-wrap gap-2 border-t px-4 pt-3" aria-label="Suggested questions">
            {suggestions.map((s) => (
              <Button
                key={s}
                size="sm"
                variant="outline"
                className="h-auto py-1 text-left whitespace-normal"
                onClick={() => send(s)}
                disabled={!aiReady}
              >
                {s}
              </Button>
            ))}
          </div>
        )}

        <form
          onSubmit={(e) => {
            e.preventDefault()
            send(text)
          }}
          className="flex flex-col gap-2 border-t p-4 sm:flex-row sm:items-end"
          aria-label="Question composer"
        >
          <Textarea
            value={text}
            onChange={(e) => setText(e.target.value)}
            placeholder={projectId ? 'Ask a question about your data…' : 'Select a project first'}
            aria-label="Question"
            rows={2}
            maxLength={1000}
            className="resize-none"
            disabled={!aiReady || !projectId}
            onKeyDown={(e) => {
              if (e.key === 'Enter' && (e.metaKey || e.ctrlKey)) {
                e.preventDefault()
                send(text)
              }
            }}
          />
          <Button type="submit" disabled={!aiReady || !projectId || !text.trim() || ask.isPending}>
            <Send /> Ask
          </Button>
        </form>
      </Card>

      <div className="min-w-0 space-y-4">
        <Card>
          <CardHeader>
            <CardTitle>Example questions</CardTitle>
            <CardDescription>Select one to fill the question box.</CardDescription>
          </CardHeader>
          <CardContent className="flex flex-col gap-2">
            {EXAMPLES.map((q) => (
              <Button
                key={q}
                variant="outline"
                className="h-auto justify-start py-2 text-left whitespace-normal"
                onClick={() => setText(q)}
              >
                {q}
              </Button>
            ))}
          </CardContent>
        </Card>
        <Card>
          <CardHeader>
            <CardTitle>Conversation</CardTitle>
            <CardDescription>Follow-ups build on the previous question.</CardDescription>
          </CardHeader>
          <CardContent className="space-y-2">
            <Select
              aria-label="Previous conversations"
              value=""
              disabled={!history.data?.items.length}
              onChange={(e) => {
                const id = e.target.value
                if (!id) return
                openConversation(id).then(
                  (c) => {
                    setConversationId(c.id)
                    setTurns(
                      c.messages
                        .filter((m) => m.status === 'success')
                        .map((m) =>
                          m.role === 'user'
                            ? { id: nextId.current++, role: 'user' as const, text: m.content }
                            : {
                                id: nextId.current++,
                                role: 'assistant' as const,
                                text: m.content,
                                restored: true,
                              },
                        ),
                    )
                  },
                  (err) => toast.error(errorText(err)),
                )
              }}
            >
              <option value="">
                {history.data?.items.length
                  ? 'Open a previous conversation…'
                  : 'No previous conversations'}
              </option>
              {(history.data?.items ?? []).map((c) => (
                <option key={c.id} value={c.id}>
                  {c.title} ({c.message_count})
                </option>
              ))}
            </Select>
            <div className="flex gap-2">
              <Button variant="ghost" size="sm" onClick={clear} disabled={turns.length === 0}>
                Clear conversation
              </Button>
              <Button
                variant="ghost"
                size="sm"
                disabled={!conversationId || remove.isPending}
                onClick={() =>
                  conversationId &&
                  remove.mutate(conversationId, {
                    onSuccess: () => {
                      clear()
                      toast.success('Conversation deleted.')
                    },
                    onError: (e) => toast.error(errorText(e)),
                  })
                }
              >
                <Trash2 /> Delete
              </Button>
            </div>
          </CardContent>
        </Card>
      </div>
    </div>
  )
}
