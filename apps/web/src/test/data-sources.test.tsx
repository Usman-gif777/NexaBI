import { fireEvent, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import {
  filterDataSources,
  sortDataSources,
  validateFileForUpload,
} from '@/features/data-sources/utils'
import { FakeBackend, renderApp } from '@/test/fake-backend'

let backend: FakeBackend
beforeEach(() => {
  backend = new FakeBackend()
  backend.install()
})
afterEach(() => vi.unstubAllGlobals())

const file = (name: string, content = 'a,b\n1,2\n') => new File([content], name)

describe('Data Sources page – listing', () => {
  it('shows an empty state with no files', async () => {
    backend.addProject()
    renderApp('/data-sources')
    expect(await screen.findByText('No data sources yet')).toBeInTheDocument()
  })

  it('lists file name, project, type, size and status; filters and sorts', async () => {
    const user = userEvent.setup()
    const a = backend.addProject({ name: 'Alpha' })
    const b = backend.addProject({ name: 'Beta' })
    backend.addDataSource(a, { original_filename: 'sales.xlsx', file_size: 5000 })
    backend.addDataSource(b, {
      original_filename: 'stock.csv',
      file_extension: 'csv',
      file_size: 90000,
    })
    renderApp('/data-sources')
    const row = (await screen.findByText('sales.xlsx')).closest('tr')!
    expect(within(row).getByText('Alpha')).toBeInTheDocument()
    expect(within(row).getByText('XLSX')).toBeInTheDocument()
    expect(within(row).getByText('4.9 KB')).toBeInTheDocument()
    expect(within(row).getByText('Uploaded')).toBeInTheDocument()

    await user.type(screen.getByLabelText('Search data sources'), 'stock')
    expect(screen.queryByText('sales.xlsx')).toBeNull()
    await user.clear(screen.getByLabelText('Search data sources'))

    await user.selectOptions(screen.getByLabelText('Filter by file type'), 'xlsx')
    expect(screen.queryByText('stock.csv')).toBeNull()
    await user.selectOptions(screen.getByLabelText('Filter by file type'), 'all')

    await user.selectOptions(screen.getByLabelText('Filter by project'), b.id)
    expect(screen.queryByText('sales.xlsx')).toBeNull()
    await user.selectOptions(screen.getByLabelText('Filter by project'), 'all')

    await user.selectOptions(screen.getByLabelText('Sort data sources'), 'size_desc')
    const names = screen
      .getAllByRole('button')
      .filter((x) => /\.(xlsx|csv)$/.test(x.textContent ?? ''))
    expect(names[0]).toHaveTextContent('stock.csv')
  })

  it('opens details with an Explorer link and a download link', async () => {
    const user = userEvent.setup()
    const p = backend.addProject()
    const d = backend.addDataSource(p, { original_filename: 'detail.xlsx' })
    renderApp('/data-sources')
    await user.click(await screen.findByRole('button', { name: 'View details of detail.xlsx' }))
    const dialog = await screen.findByRole('dialog')
    expect(within(dialog).getByRole('link', { name: /Open in Data Explorer/ })).toHaveAttribute(
      'href',
      `/data-sources/${d.id}`,
    )
    const link = within(dialog).getByRole('link', { name: /Download original/ })
    expect(link.getAttribute('href')).toMatch(new RegExp(`/data-sources/${d.id}/download$`))
  })

  it('deletes a data source after confirmation', async () => {
    const user = userEvent.setup()
    const p = backend.addProject()
    backend.addDataSource(p, { original_filename: 'gone.csv', file_extension: 'csv' })
    renderApp('/data-sources')
    await user.click(await screen.findByRole('button', { name: 'Delete gone.csv' }))
    await user.click(
      within(await screen.findByRole('alertdialog')).getByRole('button', { name: 'Delete file' }),
    )
    await waitFor(() => expect(screen.queryByText('gone.csv')).toBeNull())
    expect(backend.dataSources).toHaveLength(0)
  })
})

describe('Upload interaction', () => {
  it('is disabled until a project is selected', async () => {
    backend.addProject({ name: 'Target' })
    renderApp('/data-sources')
    const browse = await screen.findByRole('button', { name: 'Browse files' })
    expect(browse).toBeDisabled()
  })

  it('guides the user to create a project when none exist', async () => {
    renderApp('/data-sources')
    expect(await screen.findByText(/Create a project before uploading data/)).toBeInTheDocument()
  })

  it('uploads multiple files via the file picker, with progress and success feedback', async () => {
    const user = userEvent.setup()
    const p = backend.addProject({ name: 'Target' })
    renderApp('/data-sources')
    await screen.findByRole('option', { name: 'Target' })
    await user.selectOptions(screen.getByLabelText('Upload to project'), p.id)
    expect(screen.getByRole('button', { name: 'Browse files' })).toBeEnabled()

    await user.upload(screen.getByLabelText('Choose files to upload'), [
      file('one.csv'),
      file('two.csv', 'x,y\n3,4\n'),
    ])

    expect(await screen.findByText('2 files uploaded')).toBeInTheDocument()
    expect(backend.uploads).toEqual(['one.csv', 'two.csv'])
    const list = screen.getByRole('list', { name: 'Upload progress' })
    expect(within(list).getAllByText(/Uploaded ·/)).toHaveLength(2)
    // listing refreshed from the backend
    expect(await screen.findAllByText('one.csv')).not.toHaveLength(0)
  })

  it('uploads files dropped onto the drop area', async () => {
    const p = backend.addProject({ name: 'Target' })
    renderApp(`/projects/${p.id}?tab=data-sources`)
    const zone = await screen.findByTestId('dropzone')
    fireEvent.drop(zone, { dataTransfer: { files: [file('dropped.csv')] } })
    expect(await screen.findByText('File uploaded')).toBeInTheDocument()
    expect(backend.uploads).toEqual(['dropped.csv'])
  })

  it('rejects unsupported files client-side without calling the backend', async () => {
    const p = backend.addProject()
    renderApp(`/projects/${p.id}?tab=data-sources`)
    const zone = await screen.findByTestId('dropzone')
    fireEvent.drop(zone, { dataTransfer: { files: [file('virus.exe', 'MZ')] } })
    expect(await screen.findByText(/Unsupported file type/)).toBeInTheDocument()
    expect(backend.uploads).toEqual([])
  })

  it('shows the backend error message when an upload is rejected', async () => {
    const p = backend.addProject()
    backend.uploadError = {
      status: 409,
      code: 'conflict',
      message: 'This exact file has already been uploaded to the project.',
    }
    renderApp(`/projects/${p.id}?tab=data-sources`)
    const zone = await screen.findByTestId('dropzone')
    fireEvent.drop(zone, { dataTransfer: { files: [file('dup.csv')] } })
    expect(await screen.findByText(/already been uploaded/)).toBeInTheDocument()
    expect(await screen.findByText('1 file was not uploaded')).toBeInTheDocument()
  })
})

describe('data source utils', () => {
  const mk = (over: object) =>
    ({
      id: 'i',
      project_id: 'p',
      project_name: 'P',
      original_filename: 'a.csv',
      file_extension: 'csv',
      mime_type: '',
      file_size: 1,
      status: 'uploaded',
      created_at: '2026-01-01T00:00:00Z',
      updated_at: '',
      ...over,
    }) as never
  it('filters by query, project and type', () => {
    const items = [
      mk({ original_filename: 'Sales.xlsx', file_extension: 'xlsx' }),
      mk({ id: 'j', project_id: 'q', project_name: 'Q' }),
    ]
    expect(
      filterDataSources(items, { query: 'sales', projectId: 'all', fileType: 'all' }),
    ).toHaveLength(1)
    expect(filterDataSources(items, { query: '', projectId: 'q', fileType: 'all' })).toHaveLength(1)
    expect(filterDataSources(items, { query: '', projectId: 'all', fileType: 'csv' })).toHaveLength(
      1,
    )
  })
  it('sorts by name and size', () => {
    const items = [
      mk({ original_filename: 'b.csv', file_size: 1 }),
      mk({ original_filename: 'a.csv', file_size: 9 }),
    ]
    expect(sortDataSources(items, 'name_asc')[0]!.original_filename).toBe('a.csv')
    expect(sortDataSources(items, 'size_desc')[0]!.file_size).toBe(9)
  })
  it('validates files before upload', () => {
    expect(validateFileForUpload(new File(['x'], 'a.csv'))).toBeNull()
    expect(validateFileForUpload(new File(['x'], 'a.exe'))).toMatch(/Unsupported/)
    expect(validateFileForUpload(new File([], 'a.csv'))).toMatch(/empty/)
    expect(validateFileForUpload(new File(['x'], 'noext'))).toMatch(/Unsupported/)
  })
})
