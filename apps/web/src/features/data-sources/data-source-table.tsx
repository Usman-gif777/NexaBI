import { Link } from 'react-router-dom'
import { Download, Eye, FolderOpen, Trash2 } from 'lucide-react'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@/components/ui/table'
import { dataSourceDownloadUrl } from '@/features/data-sources/api'
import type { DataSource } from '@/features/data-sources/types'
import { fileTypeLabel, formatBytes } from '@/lib/format'
import { formatDate } from '@/lib/utils'

const STATUS_BADGES: Record<
  DataSource['status'],
  { label: string; variant: 'success' | 'warning' | 'default' | 'secondary' }
> = {
  uploaded: { label: 'Uploaded', variant: 'secondary' },
  pending: { label: 'Pending', variant: 'secondary' },
  processing: { label: 'Processing', variant: 'default' },
  processed: { label: 'Processed', variant: 'success' },
  partially_processed: { label: 'Partially processed', variant: 'warning' },
  failed: { label: 'Failed', variant: 'warning' },
}

export function UploadStatusBadge({ status }: { status: DataSource['status'] }) {
  const { label, variant } = STATUS_BADGES[status] ?? { label: status, variant: 'secondary' }
  return <Badge variant={variant}>{label}</Badge>
}

interface DataSourceTableProps {
  items: DataSource[]
  showProject?: boolean
  onView: (item: DataSource) => void
  onDelete: (item: DataSource) => void
}

export function DataSourceTable({
  items,
  showProject = true,
  onView,
  onDelete,
}: DataSourceTableProps) {
  return (
    <Table>
      <TableHeader>
        <TableRow>
          <TableHead>File name</TableHead>
          {showProject && <TableHead>Project</TableHead>}
          <TableHead>Type</TableHead>
          <TableHead>Size</TableHead>
          <TableHead>Uploaded</TableHead>
          <TableHead>Worksheets</TableHead>
          <TableHead>Status</TableHead>
          <TableHead className="text-right">Actions</TableHead>
        </TableRow>
      </TableHeader>
      <TableBody>
        {items.map((d) => (
          <TableRow key={d.id}>
            <TableCell className="max-w-xs">
              <button
                type="button"
                onClick={() => onView(d)}
                className="block max-w-full truncate text-left font-medium hover:text-primary hover:underline"
              >
                {d.original_filename}
              </button>
            </TableCell>
            {showProject && (
              <TableCell>
                <Link
                  to={`/projects/${d.project_id}`}
                  className="hover:text-primary hover:underline"
                >
                  {d.project_name}
                </Link>
              </TableCell>
            )}
            <TableCell>
              <Badge variant="outline">{fileTypeLabel(d.file_extension)}</Badge>
            </TableCell>
            <TableCell className="text-muted-foreground">{formatBytes(d.file_size)}</TableCell>
            <TableCell className="text-muted-foreground">{formatDate(d.created_at)}</TableCell>
            <TableCell className="text-muted-foreground">
              {d.status === 'processed' || d.status === 'partially_processed'
                ? d.worksheet_count
                : '—'}
            </TableCell>
            <TableCell>
              <UploadStatusBadge status={d.status} />
            </TableCell>
            <TableCell>
              <div className="flex justify-end gap-1">
                <Button variant="ghost" size="icon" asChild>
                  <Link
                    to={`/data-sources/${d.id}`}
                    aria-label={`Open ${d.original_filename} in Data Explorer`}
                    title="Open in Data Explorer"
                  >
                    <FolderOpen />
                  </Link>
                </Button>
                <Button
                  variant="ghost"
                  size="icon"
                  aria-label={`View details of ${d.original_filename}`}
                  onClick={() => onView(d)}
                >
                  <Eye />
                </Button>
                <Button variant="ghost" size="icon" asChild>
                  <a
                    href={dataSourceDownloadUrl(d.id)}
                    download
                    aria-label={`Download ${d.original_filename}`}
                  >
                    <Download />
                  </a>
                </Button>
                <Button
                  variant="ghost"
                  size="icon"
                  aria-label={`Delete ${d.original_filename}`}
                  onClick={() => onDelete(d)}
                >
                  <Trash2 />
                </Button>
              </div>
            </TableCell>
          </TableRow>
        ))}
      </TableBody>
    </Table>
  )
}
