import { useMemo, useState } from 'react'
import { Database, Search } from 'lucide-react'
import { EmptyState } from '@/components/common/empty-state'
import { ErrorState } from '@/components/common/error-state'
import { Card } from '@/components/ui/card'
import { Input } from '@/components/ui/input'
import { Select } from '@/components/ui/select'
import { Skeleton } from '@/components/ui/skeleton'
import { useDataSources } from '@/features/data-sources/api'
import { DataSourceDetailDialog } from '@/features/data-sources/data-source-detail-dialog'
import { DataSourceTable } from '@/features/data-sources/data-source-table'
import { DeleteDataSourceDialog } from '@/features/data-sources/delete-data-source-dialog'
import type { DataSource, DataSourceFileType } from '@/features/data-sources/types'
import {
  DATA_SOURCE_SORTS,
  type DataSourceSort,
  filterDataSources,
  sortDataSources,
} from '@/features/data-sources/utils'
import type { Project } from '@/features/projects/types'

interface DataSourceListProps {
  /** When set, lists only this project's files (no project filter/column). */
  projectId?: string
  /** Projects offered in the project filter on the global page. */
  projects?: Project[]
}

export function DataSourceList({ projectId, projects = [] }: DataSourceListProps) {
  const { data, isPending, isError, error, refetch } = useDataSources(projectId)
  const [query, setQuery] = useState('')
  const [project, setProject] = useState<string>('all')
  const [fileType, setFileType] = useState<DataSourceFileType | 'all'>('all')
  const [sort, setSort] = useState<DataSourceSort>('created_desc')
  const [viewing, setViewing] = useState<DataSource | null>(null)
  const [deleting, setDeleting] = useState<DataSource | null>(null)

  const visible = useMemo(
    () =>
      sortDataSources(filterDataSources(data ?? [], { query, projectId: project, fileType }), sort),
    [data, query, project, fileType, sort],
  )

  if (isPending) {
    return (
      <Card className="space-y-3 p-5" aria-busy="true" aria-label="Loading data sources">
        <Skeleton className="h-9 w-full" />
        <Skeleton className="h-12 w-full" />
        <Skeleton className="h-12 w-full" />
      </Card>
    )
  }
  if (isError) return <ErrorState message={error.message} onRetry={() => void refetch()} />

  if (data.length === 0) {
    return (
      <EmptyState
        icon={Database}
        title="No data sources yet"
        description="Upload an Excel or CSV file to attach it to a project. Uploaded files are stored locally and listed here."
      />
    )
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-col gap-3 lg:flex-row">
        <div className="relative max-w-sm min-w-0 flex-1">
          <Search className="absolute top-2.5 left-3 size-4 text-muted-foreground" />
          <Input
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Search files…"
            aria-label="Search data sources"
            className="pl-9"
          />
        </div>
        {!projectId && (
          <div className="lg:w-48">
            <Select
              value={project}
              onChange={(e) => setProject(e.target.value)}
              aria-label="Filter by project"
            >
              <option value="all">All projects</option>
              {projects.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.name}
                </option>
              ))}
            </Select>
          </div>
        )}
        <div className="lg:w-40">
          <Select
            value={fileType}
            onChange={(e) => setFileType(e.target.value as DataSourceFileType | 'all')}
            aria-label="Filter by file type"
          >
            <option value="all">All types</option>
            <option value="xlsx">XLSX</option>
            <option value="xls">XLS</option>
            <option value="csv">CSV</option>
          </Select>
        </div>
        <div className="lg:w-44">
          <Select
            value={sort}
            onChange={(e) => setSort(e.target.value as DataSourceSort)}
            aria-label="Sort data sources"
          >
            {DATA_SOURCE_SORTS.map((s) => (
              <option key={s.value} value={s.value}>
                {s.label}
              </option>
            ))}
          </Select>
        </div>
      </div>

      {visible.length === 0 ? (
        <EmptyState
          icon={Search}
          title="No matching files"
          description="Try a different search term or filter."
        />
      ) : (
        <Card>
          <DataSourceTable
            items={visible}
            showProject={!projectId}
            onView={setViewing}
            onDelete={setDeleting}
          />
        </Card>
      )}

      <DataSourceDetailDialog dataSource={viewing} onOpenChange={(o) => !o && setViewing(null)} />
      <DeleteDataSourceDialog dataSource={deleting} onOpenChange={(o) => !o && setDeleting(null)} />
    </div>
  )
}
