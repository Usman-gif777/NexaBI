import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { vi } from 'vitest'
import { AppRoutes } from '@/app'
import { Toaster } from '@/components/common/toaster'
import type { DataSource } from '@/features/data-sources/types'
import type { Project } from '@/features/projects/types'
import type { DashboardSummary } from '@/features/dashboards/types'
import type { Worksheet } from '@/features/worksheets/types'
import { useToastStore } from '@/lib/toast-store'

/**
 * In-memory stand-in for the HTTP boundary only (fetch + XMLHttpRequest).
 * All UI code under test is real.
 */
export class FakeBackend {
  projects: Project[] = []
  dataSources: DataSource[] = []
  /** Override to simulate a backend rejection for uploads. */
  uploadError: { status: number; code: string; message: string } | null = null
  uploads: string[] = []
  worksheets: Worksheet[] = []
  /** Data source ids whose processing should fail like a corrupted file. */
  failProcessing = new Set<string>()
  /** Per-worksheet handlers for the derived endpoints (preview/columns/profile/header-detection). */
  derived: Record<string, unknown> = {}
  requests: string[] = []
  processCalls = 0
  /** Paths that returned 404, so tests can assert the UI never requests deleted resources. */
  notFoundPaths: string[] = []
  /** Extra routes for feature tests; first match wins. */
  routes: {
    method: string
    pattern: RegExp
    handle: (m: RegExpMatchArray, body: unknown) => Response
  }[] = []
  bodies: { path: string; method: string; body: unknown }[] = []
  /** Headers (lower-cased) of the most recent request. */
  lastHeaders: Record<string, string> = {}
  /** Dashboard rows served by GET /dashboards (filtering and paging like the real API). */
  dashboards: DashboardSummary[] = []
  /** Signed-in user; null simulates no session. */
  me: { id: string; email: string; display_name: string; is_admin?: boolean } | null = {
    id: 'u-1',
    email: 'owner@example.com',
    display_name: 'Olivia Owner',
    is_admin: true,
  }

  addProject(over: Partial<Project> = {}): Project {
    const p: Project = {
      id: crypto.randomUUID(),
      name: 'Sales',
      description: '',
      status: 'active',
      created_at: '2026-01-01T00:00:00Z',
      updated_at: '2026-01-01T00:00:00Z',
      data_source_count: 0,
      total_file_size: 0,
      ...over,
    }
    this.projects = [p, ...this.projects]
    return p
  }

  addDataSource(project: Project, over: Partial<DataSource> = {}): DataSource {
    const d: DataSource = {
      id: crypto.randomUUID(),
      project_id: project.id,
      project_name: project.name,
      original_filename: 'report.xlsx',
      file_extension: 'xlsx',
      mime_type: 'application/octet-stream',
      file_size: 2048,
      status: 'uploaded',
      worksheet_count: 0,
      processing_started_at: null,
      processing_completed_at: null,
      processing_error: null,
      created_at: '2026-02-01T00:00:00Z',
      updated_at: '2026-02-01T00:00:00Z',
      ...over,
    }
    this.dataSources = [d, ...this.dataSources]
    this.refreshCounts()
    return d
  }

  private refreshCounts() {
    this.projects = this.projects.map((p) => {
      const mine = this.dataSources.filter((d) => d.project_id === p.id)
      return {
        ...p,
        data_source_count: mine.length,
        total_file_size: mine.reduce((a, d) => a + d.file_size, 0),
      }
    })
  }

  json(body: unknown, status = 200) {
    return new Response(status === 204 ? null : JSON.stringify(body), { status })
  }

  fetch = (input: RequestInfo | URL, init?: RequestInit): Promise<Response> => {
    const url = new URL(String(input))
    const method = init?.method ?? 'GET'
    const path = url.pathname.replace('/api/v1', '')
    this.requests.push(`${method} ${path}${url.search}`)
    const notFound = () => {
      this.notFoundPaths.push(path)
      return this.json({ error: { code: 'not_found', message: 'Not found' } }, 404)
    }

    if (path === '/ai/availability' && method === 'GET')
      // derived from whatever the test serves for /ai/status, like the real endpoint derives it from the settings
      return this.fetch(new URL('/api/v1/ai/status', url)).then(async (r) => {
        if (!r.ok) return this.json({ available: false })
        const st = (await r.json()) as {
          enabled?: boolean
          api_key_configured?: boolean
          provider_supported?: boolean
        }
        return this.json({
          available: Boolean(
            st.enabled && st.api_key_configured && st.provider_supported !== false,
          ),
        })
      })
    if (path === '/auth/me' && method === 'GET')
      return Promise.resolve(
        this.me
          ? this.json(this.me)
          : this.json({ error: { code: 'unauthenticated', message: 'Sign in required.' } }, 401),
      )
    if (path === '/dashboards' && method === 'GET') {
      const q = (url.searchParams.get('q') ?? '').toLowerCase()
      const st = url.searchParams.get('status')
      const pid = url.searchParams.get('project_id')
      const rows = this.dashboards.filter(
        (d) =>
          d.name.toLowerCase().includes(q) &&
          (!st || d.status === st) &&
          (!pid || d.project_id === pid),
      )
      const page = Number(url.searchParams.get('page') ?? 1)
      const size = Number(url.searchParams.get('page_size') ?? 20)
      return Promise.resolve(
        this.json({
          items: rows.slice((page - 1) * size, page * size),
          total: rows.length,
          page,
          page_size: size,
        }),
      )
    }
    if (path === '/projects' && method === 'GET') return Promise.resolve(this.json(this.projects))
    if (path === '/projects' && method === 'POST') {
      const body = JSON.parse(String(init?.body))
      const p = this.addProject({ ...body, created_at: '2026-03-01T00:00:00Z' })
      return Promise.resolve(this.json(p, 201))
    }
    const projectMatch = path.match(/^\/projects\/([^/]+)$/)
    if (projectMatch) {
      const id = projectMatch[1]
      const current = this.projects.find((p) => p.id === id)
      if (!current) return Promise.resolve(notFound())
      if (method === 'GET') return Promise.resolve(this.json(current))
      if (method === 'PUT') {
        const updated = {
          ...current,
          ...JSON.parse(String(init?.body)),
          updated_at: '2026-03-02T00:00:00Z',
        }
        this.projects = this.projects.map((p) => (p.id === id ? updated : p))
        return Promise.resolve(this.json(updated))
      }
      if (method === 'DELETE') {
        this.projects = this.projects.filter((p) => p.id !== id)
        this.dataSources = this.dataSources.filter((d) => d.project_id !== id)
        return Promise.resolve(this.json(null, 204))
      }
    }
    if (path === '/data-sources' && method === 'GET') {
      const pid = url.searchParams.get('project_id')
      if (pid && !this.projects.some((p) => p.id === pid)) return Promise.resolve(notFound())
      return Promise.resolve(
        this.json(pid ? this.dataSources.filter((d) => d.project_id === pid) : this.dataSources),
      )
    }
    const dsMatch = path.match(/^\/data-sources\/([^/]+)$/)
    if (dsMatch) {
      const d = this.dataSources.find((x) => x.id === dsMatch[1])
      if (!d) return Promise.resolve(notFound())
      if (method === 'GET') return Promise.resolve(this.json(d))
      if (method === 'DELETE') {
        this.dataSources = this.dataSources.filter((x) => x.id !== d.id)
        this.refreshCounts()
        return Promise.resolve(this.json(null, 204))
      }
    }
    this.lastHeaders = Object.fromEntries(
      Object.entries((init?.headers ?? {}) as Record<string, string>).map(([k, v]) => [
        k.toLowerCase(),
        v,
      ]),
    )
    const parsed = init?.body ? (JSON.parse(String(init.body)) as unknown) : undefined
    this.bodies.push({ path, method, body: parsed })
    for (const r of this.routes) {
      const m = path.match(r.pattern)
      if (m && r.method === method) return Promise.resolve(r.handle(m, parsed))
    }
    if (/^\/dashboards\/[^/]+\/access$/.test(path) && method === 'GET')
      return Promise.resolve(this.json({ role: 'owner', can_edit: true, can_manage: true }))
    return this.worksheetRoutes(path, method, url, init) ?? Promise.resolve(notFound())
  }

  private worksheetRoutes(path: string, method: string, url: URL, init?: RequestInit) {
    const proc = path.match(/^\/data-sources\/([^/]+)\/process$/)
    if (proc && method === 'POST') {
      const d = this.dataSources.find((x) => x.id === proc[1])
      if (!d)
        return Promise.resolve(
          this.json({ error: { code: 'not_found', message: 'Not found' } }, 404),
        )
      this.processCalls += 1
      if (this.failProcessing.has(d.id)) {
        Object.assign(d, {
          status: 'failed',
          processing_error: 'The workbook is corrupted and could not be read.',
        })
        return Promise.resolve(this.json({ data_source: d, worksheets: [] }))
      }
      const mine = this.worksheets.filter((w) => w.data_source_id === d.id)
      Object.assign(d, {
        status: 'processed',
        worksheet_count: mine.length,
        processing_error: null,
      })
      return Promise.resolve(this.json({ data_source: d, worksheets: mine }))
    }
    const list = path.match(/^\/data-sources\/([^/]+)\/worksheets$/)
    if (list && method === 'GET') {
      return Promise.resolve(this.json(this.worksheets.filter((w) => w.data_source_id === list[1])))
    }
    const one = path.match(/^\/worksheets\/([^/]+)(?:\/([a-z-]+))?$/)
    if (one) {
      const ws = this.worksheets.find((w) => w.id === one[1])
      if (!ws)
        return Promise.resolve(
          this.json({ error: { code: 'not_found', message: 'Not found' } }, 404),
        )
      const sub = one[2]
      if (!sub && method === 'GET') return Promise.resolve(this.json(ws))
      if (sub === 'selection' && method === 'PATCH') {
        ws.is_selected = JSON.parse(String(init?.body)).is_selected
        return Promise.resolve(this.json(ws))
      }
      if (sub === 'header' && method === 'PATCH') {
        const row = JSON.parse(String(init?.body)).header_row as number | null
        if (row !== null && row > 100) {
          return Promise.resolve(
            this.json(
              {
                error: {
                  code: 'invalid_header_row',
                  message: `Header row ${row} is beyond the last row with data.`,
                },
              },
              422,
            ),
          )
        }
        Object.assign(ws, {
          header_row: row ?? ws.detected_header_row,
          header_source: row === null ? 'detected' : 'manual',
          needs_header_confirmation: false,
          updated_at: new Date().toISOString(),
        })
        return Promise.resolve(this.json(ws))
      }
      if (sub === 'reprocess' && method === 'POST') return Promise.resolve(this.json(ws))
      if (sub && method === 'GET') {
        const key = `${ws.id}:${sub}`
        const handler = this.derived[key] ?? this.derived[sub]
        if (typeof handler === 'function')
          return Promise.resolve((handler as (u: URL) => Response)(url))
        if (handler !== undefined) return Promise.resolve(this.json(handler))
      }
    }
    const col = path.match(/^\/worksheets\/([^/]+)\/columns\/([^/]+)\/profile$/)
    if (col && method === 'GET' && this.derived.columnProfile) {
      return Promise.resolve(this.json(this.derived.columnProfile))
    }
    return null
  }

  /** XMLHttpRequest replacement that handles POST /projects/:id/data-sources. */
  xhrClass() {
    // eslint-disable-next-line @typescript-eslint/no-this-alias
    const backend = this
    return class FakeXHR {
      status = 0
      responseText = ''
      upload: { onprogress: ((e: ProgressEvent) => void) | null } = { onprogress: null }
      onload: (() => void) | null = null
      onerror: (() => void) | null = null
      private url = ''
      open(_method: string, url: string) {
        this.url = url
      }
      setRequestHeader() {}
      send(form: FormData) {
        const file = form.get('file') as File
        const match = new URL(this.url).pathname.match(/projects\/([^/]+)\/data-sources/)
        setTimeout(() => {
          this.upload.onprogress?.({ lengthComputable: true, loaded: 1, total: 2 } as ProgressEvent)
          if (backend.uploadError) {
            this.status = backend.uploadError.status
            this.responseText = JSON.stringify({ error: backend.uploadError })
          } else {
            const project = backend.projects.find((p) => p.id === match?.[1])!
            const ext = file.name.split('.').pop() as DataSource['file_extension']
            const d = backend.addDataSource(project, {
              original_filename: file.name,
              file_extension: ext,
              file_size: file.size,
            })
            backend.uploads.push(file.name)
            this.status = 201
            this.responseText = JSON.stringify(d)
          }
          this.onload?.()
        }, 0)
      }
    }
  }

  install() {
    vi.stubGlobal('fetch', vi.fn(this.fetch))
    vi.stubGlobal('XMLHttpRequest', this.xhrClass())
  }
}

export function renderApp(path: string) {
  useToastStore.setState({ toasts: [] })
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={[path]}>
        <AppRoutes />
        <Toaster />
      </MemoryRouter>
    </QueryClientProvider>,
  )
}
