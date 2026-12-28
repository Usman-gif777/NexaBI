import { ErrorState } from '@/components/common/error-state'
import { Badge } from '@/components/ui/badge'
import { Skeleton } from '@/components/ui/skeleton'
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@/components/ui/table'
import { useWorksheetColumns } from '@/features/worksheets/api'
import { typeLabel } from '@/features/worksheets/format'

export function ColumnsTab({ worksheetId }: { worksheetId: string }) {
  const { data, isPending, isError, error, refetch } = useWorksheetColumns(worksheetId)
  if (isPending) return <Skeleton className="h-40 w-full" aria-label="Loading columns" />
  if (isError) return <ErrorState message={error.message} onRetry={() => void refetch()} />
  if (data.length === 0) {
    return (
      <p className="py-10 text-center text-sm text-muted-foreground">No columns were detected.</p>
    )
  }
  return (
    <div className="overflow-x-auto rounded-lg border">
      <Table>
        <TableHeader>
          <TableRow>
            <TableHead>Sheet column</TableHead>
            <TableHead>Display name</TableHead>
            <TableHead>Original header</TableHead>
            <TableHead>Inferred type</TableHead>
            <TableHead>Physical</TableHead>
            <TableHead>Confidence</TableHead>
            <TableHead>Notes</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {data.map((c) => (
            <TableRow key={c.id}>
              <TableCell className="text-muted-foreground">{c.column_reference}</TableCell>
              <TableCell className="font-medium">{c.display_name}</TableCell>
              <TableCell>
                {c.original_name === null ? (
                  <span className="text-muted-foreground italic">(blank)</span>
                ) : (
                  c.original_name
                )}
              </TableCell>
              <TableCell>
                <Badge variant={c.inferred_type === 'mixed' ? 'warning' : 'secondary'}>
                  {typeLabel(c.inferred_type)}
                </Badge>
              </TableCell>
              <TableCell className="text-muted-foreground">{c.physical_type}</TableCell>
              <TableCell className="text-muted-foreground">
                {c.type_confidence === null ? '—' : `${Math.round(c.type_confidence * 100)}%`}
              </TableCell>
              <TableCell className="space-x-1">
                {c.is_blank_header && <Badge variant="warning">Blank header</Badge>}
                {c.is_duplicate_header && <Badge variant="warning">Duplicate header</Badge>}
              </TableCell>
            </TableRow>
          ))}
        </TableBody>
      </Table>
    </div>
  )
}
