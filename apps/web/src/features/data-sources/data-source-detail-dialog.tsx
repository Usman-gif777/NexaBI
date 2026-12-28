import { Download, FolderOpen } from 'lucide-react'
import { Link } from 'react-router-dom'
import { Button } from '@/components/ui/button'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { dataSourceDownloadUrl, useDataSource } from '@/features/data-sources/api'
import { UploadStatusBadge } from '@/features/data-sources/data-source-table'
import type { DataSource } from '@/features/data-sources/types'
import { fileTypeLabel, formatBytes } from '@/lib/format'
import { formatDateTime } from '@/lib/utils'

/** Shows backend-provided file metadata; worksheet detail lives in the Data Explorer. */
export function DataSourceDetailDialog({
  dataSource,
  onOpenChange,
}: {
  dataSource: DataSource | null
  onOpenChange: (open: boolean) => void
}) {
  const detail = useDataSource(dataSource?.id)
  const d = detail.data ?? dataSource

  return (
    <Dialog open={dataSource !== null} onOpenChange={onOpenChange}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle className="truncate pr-6">{d?.original_filename}</DialogTitle>
          <DialogDescription>Data source details</DialogDescription>
        </DialogHeader>
        {d && (
          <>
            <dl className="grid grid-cols-2 gap-4 text-sm">
              <div>
                <dt className="text-muted-foreground">Project</dt>
                <dd className="mt-1 font-medium">
                  <Link
                    to={`/projects/${d.project_id}`}
                    onClick={() => onOpenChange(false)}
                    className="hover:text-primary hover:underline"
                  >
                    {d.project_name}
                  </Link>
                </dd>
              </div>
              <div>
                <dt className="text-muted-foreground">File type</dt>
                <dd className="mt-1 font-medium">{fileTypeLabel(d.file_extension)}</dd>
              </div>
              <div>
                <dt className="text-muted-foreground">File size</dt>
                <dd className="mt-1 font-medium">{formatBytes(d.file_size)}</dd>
              </div>
              <div>
                <dt className="text-muted-foreground">Uploaded</dt>
                <dd className="mt-1 font-medium">{formatDateTime(d.created_at)}</dd>
              </div>
              <div>
                <dt className="text-muted-foreground">Worksheets</dt>
                <dd className="mt-1 font-medium">{d.worksheet_count}</dd>
              </div>
              <div>
                <dt className="text-muted-foreground">Status</dt>
                <dd className="mt-1">
                  <UploadStatusBadge status={d.status} />
                </dd>
              </div>
            </dl>
            {d.processing_error && (
              <p role="alert" className="rounded-lg bg-destructive/10 p-3 text-sm">
                {d.processing_error}
              </p>
            )}
            <DialogFooter>
              <Button variant="outline" asChild>
                <Link to={`/data-sources/${d.id}`} onClick={() => onOpenChange(false)}>
                  <FolderOpen /> Open in Data Explorer
                </Link>
              </Button>
              <Button asChild>
                <a href={dataSourceDownloadUrl(d.id)} download>
                  <Download /> Download original
                </a>
              </Button>
            </DialogFooter>
          </>
        )}
      </DialogContent>
    </Dialog>
  )
}
