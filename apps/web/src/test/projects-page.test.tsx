import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { FakeBackend, renderApp } from '@/test/fake-backend'

let backend: FakeBackend

beforeEach(() => {
  backend = new FakeBackend()
  backend.install()
})
afterEach(() => vi.unstubAllGlobals())

describe('My Projects page', () => {
  it('shows the empty state when there are no projects', async () => {
    renderApp('/projects')
    expect(await screen.findByText('No projects yet')).toBeInTheDocument()
  })

  it('lists projects from the backend with data source counts', async () => {
    const p = backend.addProject({ name: 'Q4 Sales', description: 'Regional revenue' })
    backend.addDataSource(p)
    backend.addDataSource(p, { original_filename: 'b.csv', file_extension: 'csv' })
    renderApp('/projects')
    expect(await screen.findByRole('link', { name: 'Q4 Sales' })).toBeInTheDocument()
    expect(screen.getByText('2 data sources')).toBeInTheDocument()
    expect(screen.getByText('Regional revenue')).toBeInTheDocument()
  })

  it('validates, creates a project and offers to open it', async () => {
    const user = userEvent.setup()
    renderApp('/projects')
    await screen.findByText('No projects yet')

    await user.click(screen.getAllByRole('button', { name: /new project|create project/i })[0]!)
    const dialog = await screen.findByRole('dialog')
    await user.click(within(dialog).getByRole('button', { name: 'Create project' }))
    expect(await within(dialog).findByText('Project name is required.')).toBeInTheDocument()

    await user.type(within(dialog).getByLabelText('Name'), '  Q4 Sales  ')
    await user.click(within(dialog).getByRole('button', { name: 'Create project' }))

    expect(await screen.findByRole('link', { name: 'Q4 Sales' })).toBeInTheDocument()
    expect(await screen.findByText('Project created')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Open project' })).toBeInTheDocument()
    expect(backend.projects[0]?.name).toBe('Q4 Sales') // trimmed
  })

  it('edits a project through the actions menu', async () => {
    const user = userEvent.setup()
    backend.addProject({ name: 'Old name' })
    renderApp('/projects')
    await user.click(await screen.findByRole('button', { name: 'Actions for Old name' }))
    await user.click(await screen.findByRole('menuitem', { name: /Edit/ }))
    const dialog = await screen.findByRole('dialog')
    const name = within(dialog).getByLabelText('Name')
    await user.clear(name)
    await user.type(name, 'New name')
    await user.selectOptions(within(dialog).getByLabelText('Status'), 'archived')
    await user.click(within(dialog).getByRole('button', { name: 'Save changes' }))
    expect(await screen.findByRole('link', { name: 'New name' })).toBeInTheDocument()
    expect(backend.projects[0]).toMatchObject({ name: 'New name', status: 'archived' })
    expect(screen.getByText('Project updated')).toBeInTheDocument()
  })

  it('warns that deleting also removes files, then deletes', async () => {
    const user = userEvent.setup()
    backend.addProject({ name: 'Doomed' })
    renderApp('/projects')
    await user.click(await screen.findByRole('button', { name: 'Actions for Doomed' }))
    await user.click(await screen.findByRole('menuitem', { name: /Delete/ }))
    const confirm = await screen.findByRole('alertdialog')
    expect(confirm).toHaveTextContent(/data source records and stored files/i)
    await user.click(within(confirm).getByRole('button', { name: 'Delete project' }))
    await waitFor(() => expect(screen.queryByRole('link', { name: 'Doomed' })).toBeNull())
    expect(backend.projects).toHaveLength(0)
  })

  it('searches, filters by status, sorts and switches view', async () => {
    const user = userEvent.setup()
    backend.addProject({
      name: 'Beta',
      created_at: '2026-01-02T00:00:00Z',
      updated_at: '2026-01-02T00:00:00Z',
    })
    backend.addProject({
      name: 'Alpha',
      status: 'archived',
      created_at: '2026-01-03T00:00:00Z',
      updated_at: '2026-01-03T00:00:00Z',
    })
    renderApp('/projects')
    await screen.findByRole('link', { name: 'Alpha' })

    await user.selectOptions(screen.getByLabelText('Sort projects'), 'name_asc')
    const order = screen.getAllByRole('link').filter((l) => /Alpha|Beta/.test(l.textContent ?? ''))
    expect(order.map((l) => l.textContent)).toEqual(['Alpha', 'Beta'])

    await user.selectOptions(screen.getByLabelText('Filter by status'), 'archived')
    expect(screen.queryByRole('link', { name: 'Beta' })).toBeNull()

    await user.selectOptions(screen.getByLabelText('Filter by status'), 'all')
    await user.type(screen.getByLabelText('Search projects'), 'zzz')
    expect(screen.getByText('No matching projects')).toBeInTheDocument()
    await user.clear(screen.getByLabelText('Search projects'))

    await user.click(screen.getByRole('button', { name: 'List view' }))
    expect(await screen.findByRole('table')).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Grid view' }))
    expect(screen.queryByRole('table')).toBeNull()
  })

  it('shows an error state when the backend is unreachable', async () => {
    vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new TypeError('down')))
    renderApp('/projects')
    expect(await screen.findByRole('alert')).toHaveTextContent(/cannot reach/i)
  })
})

describe('navigation and branding', () => {
  it.each([
    ['/', 'Welcome to NexaBI'],
    ['/projects', 'My Projects'],
    ['/data-sources', 'Data Sources'],
    ['/dashboards', 'My Dashboards'],
    ['/templates', 'Templates'],
    ['/ai-builder', 'AI Assistant'],
    ['/exports', 'Exports & Reports'],
    ['/settings', 'Settings'],
  ])('renders %s', async (path, heading) => {
    renderApp(path)
    expect(await screen.findByRole('heading', { level: 1, name: heading })).toBeInTheDocument()
  })

  it('shows the NexaBI wordmark in the sidebar and navigates via links', async () => {
    const user = userEvent.setup()
    backend.addProject({ name: 'Nav test' })
    renderApp('/')
    expect((await screen.findAllByText(/Nexa/)).length).toBeGreaterThan(0)
    await user.click(await screen.findByRole('link', { name: 'Nav test' }))
    expect(await screen.findByRole('heading', { level: 1, name: 'Nav test' })).toBeInTheDocument()
  })

  it('home shows real counts and recent uploads', async () => {
    const p = backend.addProject({ name: 'Ops' })
    backend.addDataSource(p, { original_filename: 'ops-data.csv', file_extension: 'csv' })
    renderApp('/')
    expect(await screen.findByText('ops-data.csv')).toBeInTheDocument()
    const stats = screen.getByRole('region', { name: 'Workspace overview' })
    expect(within(stats).getByText('Projects').closest('div')).toHaveTextContent('1')
    expect(within(stats).getByText('Data sources').closest('div')).toHaveTextContent('1')
  })
})
