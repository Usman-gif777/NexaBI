import { useEffect, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { GO_SHORTCUTS, isTypingTarget } from '@/components/layout/shortcuts'

const CHORD_MS = 1500

export function KeyboardShortcuts() {
  const navigate = useNavigate()
  const [help, setHelp] = useState(false)
  const armed = useRef(0)

  useEffect(() => {
    function onKey(e: KeyboardEvent) {
      if (e.ctrlKey || e.altKey || e.metaKey || e.defaultPrevented || isTypingTarget(e.target))
        return
      if (document.querySelector('[role="dialog"]') && !help) return // another dialog owns the keyboard
      if (e.key === '?') {
        setHelp((v) => !v)
        return
      }
      if (e.key === 'g') {
        armed.current = Date.now()
        return
      }
      if (armed.current && Date.now() - armed.current < CHORD_MS) {
        const hit = GO_SHORTCUTS.find((s) => s.key === e.key)
        armed.current = 0
        if (hit) {
          e.preventDefault()
          navigate(hit.to)
        }
      }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [navigate, help])

  return (
    <Dialog open={help} onOpenChange={setHelp}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Keyboard shortcuts</DialogTitle>
          <DialogDescription>
            Press <kbd>g</kbd> and then a letter. Shortcuts are off while you type in a field.
          </DialogDescription>
        </DialogHeader>
        <ul className="grid gap-1 text-sm">
          {GO_SHORTCUTS.map((s) => (
            <li key={s.key} className="flex justify-between">
              <span>{s.label}</span>
              <span>
                <kbd className="rounded border px-1.5">g</kbd>{' '}
                <kbd className="rounded border px-1.5">{s.key}</kbd>
              </span>
            </li>
          ))}
          <li className="flex justify-between">
            <span>This help</span>
            <kbd className="rounded border px-1.5">?</kbd>
          </li>
        </ul>
      </DialogContent>
    </Dialog>
  )
}
