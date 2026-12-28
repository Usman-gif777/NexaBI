import { Badge } from '@/components/ui/badge'
import { Select } from '@/components/ui/select'
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@/components/ui/table'
import { useSetRole } from '@/features/calculations/api'
import type { CatalogField, FieldCatalog } from '@/features/calculations/types'
import { toast } from '@/lib/toast-store'
import { describeError } from '@/features/calculations/utils'

const ROLE_LABEL: Record<string, string> = {
  dimension: 'Dimension',
  measure: 'Measure',
  restricted: 'Restricted',
  unusable: 'Unusable',
}

function RoleCell({ worksheetId, f }: { worksheetId: string; f: CatalogField }) {
  const setRole = useSetRole(worksheetId)
  if (f.allowed_roles.length === 0) {
    return <Badge variant="secondary">{ROLE_LABEL[f.role]}</Badge>
  }
  return (
    <div className="flex items-center gap-2">
      <div className="w-36">
        <label htmlFor={`role-${f.id}`} className="sr-only">
          Role for {f.name}
        </label>
        <Select
          id={`role-${f.id}`}
          value={f.role_source === 'user' ? f.role : `suggested:${f.role}`}
          disabled={setRole.isPending}
          onChange={(e) => {
            const v = e.target.value
            setRole.mutate(
              {
                columnId: f.id,
                role: v.startsWith('suggested') ? null : (v as 'dimension' | 'measure'),
              },
              { onError: (err) => toast.error(describeError(err)) },
            )
          }}
        >
          <option value={`suggested:${f.role}`} hidden={f.role_source === 'user'}>
            {ROLE_LABEL[f.suggested_role]} (suggested)
          </option>
          {f.allowed_roles.map((r) => (
            <option key={r} value={r}>
              {ROLE_LABEL[r]}
            </option>
          ))}
        </Select>
      </div>
      {f.role_source === 'user' && <Badge variant="outline">Changed</Badge>}
    </div>
  )
}

export function FieldCatalogPanel({ catalog }: { catalog: FieldCatalog }) {
  return (
    <section aria-label="Field catalog" className="space-y-3">
      <div className="rounded-md border">
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>Field</TableHead>
              <TableHead>Type</TableHead>
              <TableHead>Role</TableHead>
              <TableHead className="text-right">Missing</TableHead>
              <TableHead className="text-right">Distinct</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {catalog.fields.map((f) => (
              <TableRow key={f.id}>
                <TableCell>
                  <p className="font-medium">{f.name}</p>
                  <p className="max-w-xs text-xs text-muted-foreground">
                    {[...f.suggestion_reasons.slice(0, 1), ...f.notes].join(' ')}
                  </p>
                </TableCell>
                <TableCell>
                  <Badge variant="outline">{f.data_type}</Badge>
                </TableCell>
                <TableCell>
                  <RoleCell worksheetId={catalog.worksheet_id} f={f} />
                </TableCell>
                <TableCell className="text-right tabular-nums">{f.missing_count}</TableCell>
                <TableCell className="text-right tabular-nums">{f.distinct_count}</TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </div>
      <p className="text-xs text-muted-foreground">
        Roles are suggestions from detected types and profiles, never from column names. Change a
        role if the suggestion is wrong; it is saved with the worksheet.
      </p>
    </section>
  )
}
