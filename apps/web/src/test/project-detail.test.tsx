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

describe('Project detail page', () => {
  it('shows header, status, dates and overview counts from the backend', async () => {
    const p = backend.addProject({ name: 'Monthly Sales', description: 'Sales by month' })
    backend.addDataSource(p, { file_size: 3 * 1024 * 1024 })
    renderApp(`/projects/${p.id}`)
    expect(
      await screen.findByRole('heading', { level: 1, name: 'Monthly Sales' }),
    ).toBeInTheDocument()
    expect(screen.getByText('Sales by month')).toBeInTheDocument()
    expect(screen.getByText('Active')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /Edit project/ })).toBeInTheDocument()
    expect(screen.getByText('3.0 MB')).toBeInTheDocument()
    expect(screen.getByRole('tab', { name: /Overview/ })).toHaveAttribute('aria-selected', 'true')
  })

  it('switches to the Data Sources tab, listing only this project files', async () => {
    const user = userEvent.setup()
    const p = backend.addProject({ name: 'Mine' })
    const other = backend.addProject({ name: 'Other' })
    backend.addDataSource(p, { original_filename: 'mine.xlsx' })
    backend.addDataSource(other, { original_filename: 'other.xlsx' })
    renderApp(`/projects/${p.id}`)
    await user.click(await screen.findByRole('tab', { name: /Data Sources/ }))
    expect(await screen.findByText('mine.xlsx')).toBeInTheDocument()
    expect(screen.queryByText('other.xlsx')).toBeNull()
    expect(screen.getByRole('button', { name: 'Browse files' })).toBeEnabled()
  })

  it('shows an empty Dashboards tab with a create action', async () => {
    const user = userEvent.setup()
    const p = backend.addProject()
    renderApp(`/projects/${p.id}`)
    await user.click(await screen.findByRole('tab', { name: 'Dashboards' }))
    expect(await screen.findByText('No dashboards yet')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'New dashboard' })).toHaveAttribute(
      'href',
      `/projects/${p.id}/dashboards/new`,
    )
  })

  it('edits the project from the detail page', async () => {
    const user = userEvent.setup()
    const p = backend.addProject({ name: 'Before' })
    renderApp(`/projects/${p.id}`)
    await user.click(await screen.findByRole('button', { name: /Edit project/ }))
    const dialog = await screen.findByRole('dialog')
    await user.clear(within(dialog).getByLabelText('Name'))
    await user.type(within(dialog).getByLabelText('Name'), 'After')
    await user.click(within(dialog).getByRole('button', { name: 'Save changes' }))
    expect(await screen.findByRole('heading', { level: 1, name: 'After' })).toBeInTheDocument()
  })

  it('deletes the project and returns to the list', async () => {
    const user = userEvent.setup()
    const p = backend.addProject({ name: 'Bye' })
    renderApp(`/projects/${p.id}`)
    await user.click(await screen.findByRole('button', { name: 'Delete' }))
    await user.click(
      within(await screen.findByRole('alertdialog')).getByRole('button', {
        name: 'Delete project',
      }),
    )
    expect(
      await screen.findByRole('heading', { level: 1, name: 'My Projects' }),
    ).toBeInTheDocument()
    await waitFor(() => expect(backend.projects).toHaveLength(0))
    // Regression: deleting must not trigger refetches of the deleted project's resources.
    expect(backend.notFoundPaths).toEqual([])
  })

  it('deleting a project that has files does not refetch its data sources', async () => {
    const user = userEvent.setup()
    const p = backend.addProject({ name: 'With files' })
    backend.addDataSource(p)
    renderApp(`/projects/${p.id}?tab=data-sources`)
    await screen.findByText('report.xlsx')
    await user.click(screen.getByRole('button', { name: 'Delete' }))
    await user.click(
      within(await screen.findByRole('alertdialog')).getByRole('button', {
        name: 'Delete project',
      }),
    )
    expect(
      await screen.findByRole('heading', { level: 1, name: 'My Projects' }),
    ).toBeInTheDocument()
    expect(backend.dataSources).toHaveLength(0)
    expect(backend.notFoundPaths).toEqual([])
  })

  it('shows not-found for an unknown project', async () => {
    renderApp(`/projects/${crypto.randomUUID()}`)
    expect(await screen.findByText('Project not found')).toBeInTheDocument()
  })
})
