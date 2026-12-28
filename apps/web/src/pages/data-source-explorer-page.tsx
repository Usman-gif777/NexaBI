import { useEffect, useMemo, useRef, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { ArrowLeft, Calculator, Download, Loader2, RefreshCw } from 'lucide-react'
import { EmptyState } from '@/components/common/empty-state'
import { ErrorState } from '@/components/common/error-state'
import { PageHeader } from '@/components/common/page-header'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Skeleton } from '@/components/ui/skeleton'
import { TabList } from '@/components/ui/tabs'
import { dataSourceDownloadUrl, useDataSource } from '@/features/data-sources/api'
import { UploadStatusBadge } from '@/features/data-sources/data-source-table'
import { ColumnsTab } from '@/features/worksheets/columns-tab'
import { HeaderPanel } from '@/features/worksheets/header-panel'
import { PreviewTab } from '@/features/worksheets/preview-tab'
import { ProfileTab } from '@/features/worksheets/profile-tab'
import {
  useProcessDataSource,
  useReprocessWorksheet,
  useWorksheets,
} from '@/features/worksheets/api'
import { WorksheetNav } from '@/features/worksheets/worksheet-nav'
import { ApiError } from '@/lib/api-client'
import { fileTypeLabel, formatBytes } from '@/lib/format'
import { toast } from '@/lib/toast-store'
import { Database } from 'lucide-react'

const TABS = [
  { value: 'preview', label: 'Preview' },
  { value: 'columns', label: 'Columns' },
  { value: 'profile', label: 'Profile' },
]

export function DataSourceExplorerPage() {
  const { dataSourceId } = useParams()
  const source = useDataSource(dataSourceId)
  const process = useProcessDataSource()
  const reprocessSheet = useReprocessWorksheet()
  const status = source.data?.status
  const worksheets = useWorksheets(
    dataSourceId,
    status === 'processed' || status === 'partially_processed',
  )
  const [activeId, setActiveId] = useState<string | null>(null)
  const [tab, setTab] = useState('preview')
  const started = useRef<string | null>(null)

  // Newly uploaded files are analysed automatically, exactly once per page visit.
  useEffect(() => {
    if (dataSourceId && status === 'uploaded' && started.current !== dataSourceId) {
      started.current = dataSourceId
      process.mutate(dataSourceId, {
        onError: (e) => toast.error(e instanceof ApiError ? e.message : 'Processing failed.'),
      })
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [dataSourceId, status])

  const list = useMemo(() => worksheets.data ?? [], [worksheets.data])
  const active =
    list.find((w) => w.id === activeId) ??
    list.find((w) => w.status === 'processed' && !w.is_hidden) ??
    list.find((w) => w.status === 'processed') ??
    list[0]

  const back = (
    <Button variant="ghost" size="sm" asChild className="-ml-2 w-fit">
      <Link to="/data-sources">
        <ArrowLeft /> All data sources
      </Link>
    </Button>
  )

  if (source.isPending) {
    return (
      <div className="space-y-4" aria-busy="true" aria-label="Loading data source">
        {back}
        <Skeleton className="h-8 w-64" />
        <Skeleton className="h-64 w-full" />
      </div>
    )
  }
  if (source.isError) {
    const notFound = source.error instanceof ApiError && source.error.status === 404
    return (
      <div className="space-y-4">
        {back}
        {notFound ? (
          <EmptyState
            icon={Database}
            title="Data source not found"
            description="It may have been deleted."
          />
        ) : (
          <ErrorState message={source.error.message} onRetry={() => void source.refetch()} />
        )}
      </div>
    )
  }

  const ds = source.data
  const busy = process.isPending || ds.status === 'processing' || ds.status === 'uploaded'
  const reprocessAll = () =>
    process.mutate(ds.id, {
      onSuccess: (r) => {
        if (r.data_source.status === 'failed') toast.error('The file could not be processed.')
        else toast.success('File reprocessed.')
      },
      onError: (e) => toast.error(e instanceof ApiError ? e.message : 'Processing failed.'),
    })

  return (
    <div className="space-y-6">
      {back}
      <PageHeader
        title={ds.original_filename}
        description={`${ds.project_name} · ${fileTypeLabel(ds.file_extension)} · ${formatBytes(ds.file_size)}`}
        actions={
          <>
            <UploadStatusBadge status={ds.status} />
            <Button variant="outline" size="sm" disabled={busy} onClick={reprocessAll}>
              <RefreshCw className={busy ? 'animate-spin' : ''} /> Reprocess
            </Button>
            <Button variant="outline" size="sm" asChild>
              <a
                href={dataSourceDownloadUrl(ds.id)}
                download
                aria-label={`Download ${ds.original_filename}`}
              >
                <Download /> Download
              </a>
            </Button>
          </>
        }
      />

      {busy && (
        <div
          role="status"
          className="flex items-center gap-3 rounded-xl border bg-card px-4 py-6 text-sm"
        >
          <Loader2 className="size-5 animate-spin text-primary" />
          Reading workbook and profiling data…
        </div>
      )}

      {!busy && ds.status === 'failed' && (
        <ErrorState
          title="This file could not be processed"
          message={ds.processing_error ?? 'The file could not be read.'}
          onRetry={reprocessAll}
        />
      )}

      {!busy && ds.status === 'partially_processed' && ds.processing_error && (
        <p
          role="alert"
          className="rounded-md border border-warning/40 bg-warning/10 px-3 py-2 text-sm"
        >
          {ds.processing_error} The affected worksheets are marked as failed.
        </p>
      )}

      {!busy && (ds.status === 'processed' || ds.status === 'partially_processed') && (
        <>
          {worksheets.isPending && (
            <Skeleton className="h-64 w-full" aria-label="Loading worksheets" />
          )}
          {worksheets.isError && (
            <ErrorState
              message={worksheets.error.message}
              onRetry={() => void worksheets.refetch()}
            />
          )}
          {worksheets.isSuccess && list.length === 0 && (
            <EmptyState
              icon={Database}
              title="No worksheets found"
              description="The file does not contain any worksheets."
            />
          )}
          {worksheets.isSuccess && list.length > 0 && active && (
            <div className="grid gap-6 lg:grid-cols-[16rem_1fr]">
              <WorksheetNav worksheets={list} activeId={active.id} onSelect={setActiveId} />
              <div className="min-w-0 space-y-4">
                <div className="flex flex-wrap items-center gap-2">
                  <h2 className="text-lg font-semibold">{active.name}</h2>
                  {active.is_selected && <Badge variant="success">Selected for analysis</Badge>}
                  {active.is_hidden && <Badge variant="outline">Hidden in Excel</Badge>}
                  <Button
                    variant="ghost"
                    size="sm"
                    className="ml-auto"
                    disabled={reprocessSheet.isPending}
                    onClick={() =>
                      reprocessSheet.mutate(
                        { id: active.id },
                        {
                          onSuccess: () => toast.success(`Reprocessed “${active.name}”.`),
                          onError: (e) =>
                            toast.error(e instanceof ApiError ? e.message : 'Reprocessing failed.'),
                        },
                      )
                    }
                  >
                    <RefreshCw className={reprocessSheet.isPending ? 'animate-spin' : ''} />{' '}
                    Reprocess worksheet
                  </Button>
                  {active.status === 'processed' && (
                    <Button asChild variant="outline" size="sm">
                      <Link to={`/calculations/${active.id}`}>
                        <Calculator /> Open Calculation Workspace
                      </Link>
                    </Button>
                  )}
                </div>

                {active.status === 'empty' && (
                  <EmptyState
                    icon={Database}
                    title="This worksheet is empty"
                    description="It contains no values, so there is nothing to preview or profile."
                  />
                )}
                {active.status === 'failed' && (
                  <ErrorState
                    title="This worksheet could not be read"
                    message={active.error_message ?? 'The worksheet could not be processed.'}
                    onRetry={() => reprocessSheet.mutate({ id: active.id })}
                  />
                )}
                {active.status === 'processed' && (
                  <>
                    <HeaderPanel worksheet={active} />
                    <TabList tabs={TABS} value={tab} onChange={setTab} label="Worksheet views" />
                    <div role="tabpanel" id={`panel-${tab}`} aria-labelledby={`tab-${tab}`}>
                      {tab === 'preview' && (
                        <PreviewTab
                          key={`${active.id}-${active.updated_at}`}
                          worksheetId={active.id}
                        />
                      )}
                      {tab === 'columns' && <ColumnsTab worksheetId={active.id} />}
                      {tab === 'profile' && <ProfileTab worksheetId={active.id} />}
                    </div>
                  </>
                )}
              </div>
            </div>
          )}
        </>
      )}
    </div>
  )
}
