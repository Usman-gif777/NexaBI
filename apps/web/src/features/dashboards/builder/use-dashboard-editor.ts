import { setHistoryGuard, UNSAVED_MESSAGE } from '@/lib/history-guard'
import { useCallback, useEffect, useMemo, useReducer, useRef, useState } from 'react'
import { ApiError } from '@/lib/api-client'
import { describeError } from '@/features/calculations/utils'
import { useSaveDocument, type DocumentBody } from '@/features/dashboards/api'
import {
  bodyOf,
  draftFromModel,
  editorReducer,
  initEditor,
  isDirty,
  type Draft,
  type EditorAction,
} from '@/features/dashboards/builder/editor-state'
import type { DashboardModel } from '@/features/dashboards/types'

export type SaveStatus = 'idle' | 'saving' | 'saved' | 'error' | 'conflict'

export function documentOf(d: Draft, baseVersion: number): DocumentBody {
  return {
    base_version: baseVersion,
    name: d.name,
    description: d.description,
    pages: d.pages.map((p) => ({
      id: p.id,
      name: p.name,
      description: p.description,
      widgets: p.widgets.map((w) => ({ id: w.id, body: bodyOf(w) })),
    })),
    filters: d.filters.map((f) => ({
      id: f.id,
      title: f.title,
      scope: f.scope,
      page_id: f.page_id,
      widget_id: f.widget_id,
      worksheet_id: f.worksheet_id ?? '',
      column_id: f.column_id,
      filter_type: f.filter_type,
      default_value: f.default_value,
    })),
  }
}

/**
 * Server state (the saved dashboard) and editing state (the draft + history) are kept apart.
 * Save is explicit, single-flight and carries `base_version`, so an older request can never
 * overwrite a newer saved version.
 */
export function useDashboardEditor(dashboard: DashboardModel) {
  const [state, dispatch] = useReducer(editorReducer, dashboard, (d) =>
    initEditor(draftFromModel(d)),
  )
  const save = useSaveDocument(dashboard.id)
  const version = useRef(dashboard.config_version)
  const inFlight = useRef(false)
  const [status, setStatus] = useState<SaveStatus>('idle')
  const [error, setError] = useState<string | null>(null)
  const [savedAt, setSavedAt] = useState<string | null>(null)
  const dirty = useMemo(() => isDirty(state), [state])

  // The dashboard changed outside the editor (publish, refresh of the model): adopt it when clean.
  useEffect(() => {
    if (dashboard.config_version !== version.current && !inFlight.current && !dirty) {
      version.current = dashboard.config_version
      dispatch({ type: 'reset', draft: draftFromModel(dashboard) })
    } else if (dashboard.config_version === version.current && dashboard.status) {
      // status-only changes keep the draft
    }
  }, [dashboard, dirty])

  const doSave = useCallback(async (): Promise<boolean> => {
    if (inFlight.current) return false
    inFlight.current = true
    setStatus('saving')
    setError(null)
    const requested = state.present
    try {
      const res = await save.mutateAsync(documentOf(requested, version.current))
      version.current = res.config_version
      dispatch({ type: 'saved', draft: draftFromModel(res), requested })
      setSavedAt(res.updated_at)
      setStatus('saved')
      return true
    } catch (e) {
      if (e instanceof ApiError && e.status === 409) {
        setStatus('conflict')
        setError(describeError(e))
      } else {
        setStatus('error')
        setError(describeError(e))
      }
      return false
    } finally {
      inFlight.current = false
    }
  }, [save, state.present])

  /** Discards the draft and loads the server's version (used to resolve a conflict). */
  const reload = useCallback((fresh: DashboardModel) => {
    version.current = fresh.config_version
    dispatch({ type: 'reset', draft: draftFromModel(fresh) })
    setStatus('idle')
    setError(null)
  }, [])

  return {
    draft: state.present,
    dirty,
    canUndo: state.past.length > 0,
    canRedo: state.future.length > 0,
    dispatch: dispatch as (a: EditorAction) => void,
    save: doSave,
    /** The current draft as a Save-shaped document, carrying the version the editor is based on. */
    getDocument: () => documentOf(state.present, version.current),
    reload,
    // Any edit after a successful save returns the indicator to "unsaved".
    status: dirty && status === 'saved' ? ('idle' as SaveStatus) : status,
    error,
    savedAt,
  }
}

/** Warns before the page is closed, reloaded or navigated away from with unsaved changes. */
export function useUnsavedGuard(dirty: boolean) {
  useEffect(() => {
    if (!dirty) return
    const beforeUnload = (e: BeforeUnloadEvent) => {
      e.preventDefault()
      e.returnValue = ''
    }
    const onClick = (e: MouseEvent) => {
      const a = (e.target as HTMLElement | null)?.closest?.('a[href]') as HTMLAnchorElement | null
      if (!a || a.target === '_blank' || e.defaultPrevented) return
      const url = new URL(a.href, window.location.href)
      if (url.origin !== window.location.origin) return
      if (url.pathname === window.location.pathname && url.search === window.location.search) return
      if (!window.confirm(UNSAVED_MESSAGE)) {
        e.preventDefault()
        e.stopPropagation()
      }
    }
    window.addEventListener('beforeunload', beforeUnload)
    document.addEventListener('click', onClick, true)
    setHistoryGuard(true)
    return () => {
      window.removeEventListener('beforeunload', beforeUnload)
      document.removeEventListener('click', onClick, true)
      setHistoryGuard(false)
    }
  }, [dirty])
}
