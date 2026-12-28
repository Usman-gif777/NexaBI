import { useState } from 'react'
import { ArrowLeft, ArrowRight, Pencil, Plus, Trash2 } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { TabList } from '@/components/ui/tabs'
import { ConfirmDelete } from '@/features/calculations/confirm-delete'
import type { DraftPage } from '@/features/dashboards/builder/editor-state'

/** Page navigation. Switching pages works in both modes; add/rename/reorder/delete only while editing. */
export function DraftPageTabs({
  pages,
  activeId,
  editing,
  onChange,
  onAdd,
  onRename,
  onMove,
  onRemove,
}: {
  pages: DraftPage[]
  activeId: string
  editing: boolean
  onChange: (id: string) => void
  onAdd: (name: string) => void
  onRename: (id: string, name: string) => void
  onMove: (id: string, delta: -1 | 1) => void
  onRemove: (id: string) => void
}) {
  const [mode, setMode] = useState<'idle' | 'add' | 'rename'>('idle')
  const [name, setName] = useState('')
  const [confirm, setConfirm] = useState(false)
  const active = pages.find((p) => p.id === activeId)
  const index = pages.findIndex((p) => p.id === activeId)
  const last = pages.length <= 1

  const submit = () => {
    const v = name.trim()
    if (!v) return
    if (mode === 'add') onAdd(v)
    else if (active) onRename(active.id, v)
    setMode('idle')
  }
  const remove = () => {
    if (!active) return
    const next = pages[index + 1] ?? pages[index - 1]
    onRemove(active.id)
    if (next) onChange(next.id)
    setConfirm(false)
  }

  return (
    <div className="space-y-2">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="min-w-0 overflow-x-auto">
          <TabList
            label="Dashboard pages"
            tabs={pages.map((p) => ({ value: p.id, label: p.name, badge: p.widgets.length }))}
            value={activeId}
            onChange={onChange}
          />
        </div>
        {editing && (
          <div className="flex flex-wrap items-center gap-1">
            <Button
              variant="ghost"
              size="icon"
              aria-label="Move page left"
              disabled={index <= 0}
              onClick={() => active && onMove(active.id, -1)}
            >
              <ArrowLeft className="size-4" />
            </Button>
            <Button
              variant="ghost"
              size="icon"
              aria-label="Move page right"
              disabled={index >= pages.length - 1}
              onClick={() => active && onMove(active.id, 1)}
            >
              <ArrowRight className="size-4" />
            </Button>
            <Button
              variant="ghost"
              size="sm"
              onClick={() => {
                setName(active?.name ?? '')
                setMode('rename')
              }}
            >
              <Pencil className="size-4" /> Rename
            </Button>
            <Button
              variant="ghost"
              size="sm"
              disabled={last}
              title={last ? 'A dashboard needs at least one page' : undefined}
              onClick={() => (active && active.widgets.length === 0 ? remove() : setConfirm(true))}
            >
              <Trash2 className="size-4" /> Delete page
            </Button>
            <Button
              variant="outline"
              size="sm"
              onClick={() => {
                setName('')
                setMode('add')
              }}
            >
              <Plus className="size-4" /> Add page
            </Button>
          </div>
        )}
      </div>
      {editing && mode !== 'idle' && (
        <form
          className="flex max-w-md items-center gap-2"
          onSubmit={(e) => {
            e.preventDefault()
            submit()
          }}
        >
          <Input
            autoFocus
            value={name}
            maxLength={120}
            onChange={(e) => setName(e.target.value)}
            aria-label={mode === 'add' ? 'New page name' : 'Page name'}
            placeholder="Page name"
          />
          <Button type="submit" size="sm" disabled={!name.trim()}>
            {mode === 'add' ? 'Add' : 'Save'}
          </Button>
          <Button type="button" size="sm" variant="ghost" onClick={() => setMode('idle')}>
            Cancel
          </Button>
        </form>
      )}
      <ConfirmDelete
        title={`Delete page “${active?.name ?? ''}”?`}
        description={`This page and its ${active?.widgets.length ?? 0} widget(s) are removed from the dashboard once you save. Your data sources, worksheets and KPIs are not affected.`}
        open={confirm}
        pending={false}
        error={null}
        onOpenChange={setConfirm}
        onConfirm={remove}
      />
    </div>
  )
}
