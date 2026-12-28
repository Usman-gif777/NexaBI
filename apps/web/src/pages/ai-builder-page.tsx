import { useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { PageHeader } from '@/components/common/page-header'
import { Badge } from '@/components/ui/badge'
import { Card } from '@/components/ui/card'
import { TabList } from '@/components/ui/tabs'
import { useAIAvailability } from '@/features/ai/api'
import { BuildPanel } from '@/features/ai/build-panel'
import { ChatPanel } from '@/features/ai/chat-panel'
import { InsightsPanel } from '@/features/ai/insights-panel'
import type { WorkspaceSelection } from '@/features/ai/workspace'
import { WorkspaceCard, type WorkspaceState } from '@/features/ai/workspace-card'
import { useProjects } from '@/features/projects/api'
import { useWorksheets } from '@/features/worksheets/api'

type Tab = 'build' | 'ask' | 'insights'

export function AiBuilderPage() {
  const status = useAIAvailability()
  const projects = useProjects()
  const [ws, setWs] = useState<WorkspaceState>({
    projectId: '',
    dataSourceId: '',
    worksheetIds: [],
  })
  const [tab, setTab] = useState<Tab>('build')
  const [prefill, setPrefill] = useState({ text: '', n: 0 })
  const sheets = useWorksheets(ws.dataSourceId || undefined)
  const sheetOptions = useMemo(
    () =>
      (sheets.data ?? [])
        .filter((w) => w.status === 'processed')
        .filter((w) => ws.worksheetIds.length === 0 || ws.worksheetIds.includes(w.id))
        .map((w) => ({ id: w.id, name: w.name })),
    [sheets.data, ws.worksheetIds],
  )

  const ai = status.data
  const aiReady = Boolean(ai?.available)
  const selection: WorkspaceSelection = {
    ...ws,
    aiReady,
    noProjects: projects.isSuccess && projects.data.length === 0,
  }

  return (
    <>
      <PageHeader
        title="AI Assistant"
        description="Build dashboards, ask questions and get insights. AI sees column names and types only; every number is calculated by the BI engine."
        actions={
          ai && (
            <Badge variant={aiReady ? 'success' : 'warning'}>
              {aiReady ? 'AI ready' : 'AI not available'}
            </Badge>
          )
        }
      />

      {ai && !aiReady && (
        <Card className="mb-4 border-warning/50 p-4 text-sm" role="status">
          <p className="font-medium">AI is not available right now.</p>
          <p className="text-muted-foreground">
            AI is switched off or not fully set up on this server. Everything else in NexaBI keeps
            working. See{' '}
            <Link className="underline" to="/settings">
              Settings
            </Link>
            .
          </p>
        </Card>
      )}

      <div className="mb-4">
        <WorkspaceCard value={ws} onChange={setWs} />
      </div>

      <div className="mb-4">
        <TabList
          label="AI tools"
          value={tab}
          onChange={(v) => setTab(v as Tab)}
          tabs={[
            { value: 'build', label: 'Build dashboard' },
            { value: 'ask', label: 'Ask your data' },
            { value: 'insights', label: 'Insights' },
          ]}
        />
      </div>

      {tab === 'build' && <BuildPanel key={ws.projectId} {...selection} />}
      {tab === 'ask' && (
        <ChatPanel key={`${ws.projectId}:${prefill.n}`} {...selection} initialText={prefill.text} />
      )}
      {tab === 'insights' && (
        <InsightsPanel
          {...selection}
          sheets={sheetOptions}
          onAsk={(q) => {
            setPrefill((p) => ({ text: q, n: p.n + 1 }))
            setTab('ask')
          }}
        />
      )}
    </>
  )
}
