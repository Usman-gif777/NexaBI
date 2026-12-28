import { FileDown, History } from 'lucide-react'
import { AvailabilityBadge } from '@/components/common/availability-badge'
import { EmptyState } from '@/components/common/empty-state'
import { PageHeader } from '@/components/common/page-header'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@/components/ui/table'

const FORMATS = [
  { format: 'PDF', use: 'Print-ready multi-page dashboard reports' },
  { format: 'PNG', use: 'Image snapshots of a dashboard page' },
  { format: 'PPTX', use: 'Editable PowerPoint presentations' },
  { format: 'XLSX', use: 'Underlying data as an Excel workbook' },
  { format: 'CSV', use: 'Underlying data as plain text' },
]

export function ExportsPage() {
  return (
    <>
      <PageHeader
        title="Exports & Reports"
        description="Export dashboards into professional reports."
        actions={<AvailabilityBadge phase="Phase 7" />}
      />

      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <History className="size-4" /> Export history
          </CardTitle>
          <CardDescription>Exports you generate will be recorded here.</CardDescription>
        </CardHeader>
        <CardContent>
          <EmptyState
            icon={FileDown}
            title="No exports yet"
            description="Exporting is not available yet. It will be added in Phase 7."
          />
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Planned export formats</CardTitle>
          <CardDescription>Formats that will be supported in Phase 7.</CardDescription>
        </CardHeader>
        <CardContent>
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Format</TableHead>
                <TableHead>Intended use</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {FORMATS.map((f) => (
                <TableRow key={f.format}>
                  <TableCell className="font-medium">{f.format}</TableCell>
                  <TableCell className="text-muted-foreground">{f.use}</TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </CardContent>
      </Card>
    </>
  )
}
