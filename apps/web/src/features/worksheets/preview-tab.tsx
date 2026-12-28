import { useEffect, useRef, useState } from 'react'
import { ChevronLeft, ChevronRight, Search } from 'lucide-react'
import { ErrorState } from '@/components/common/error-state'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Select } from '@/components/ui/select'
import { Skeleton } from '@/components/ui/skeleton'
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@/components/ui/table'
import { useWorksheetPreview } from '@/features/worksheets/api'
import { formatCell, typeLabel } from '@/features/worksheets/format'

const PAGE_SIZES = [25, 50, 100, 200]

export function PreviewTab({ worksheetId }: { worksheetId: string }) {
  const [page, setPage] = useState(1)
  const [size, setSize] = useState(50)
  const [input, setInput] = useState('')
  const [search, setSearch] = useState('')

  const appliedSearch = useRef('')
  useEffect(() => {
    const t = setTimeout(() => {
      const next = input.trim()
      // Only a real change of the search text resets paging (not the initial mount).
      if (next === appliedSearch.current) return
      appliedSearch.current = next
      setSearch(next)
      setPage(1)
    }, 300)
    return () => clearTimeout(t)
  }, [input])

  const { data, isPending, isError, error, refetch, isPlaceholderData } = useWorksheetPreview(
    worksheetId,
    page,
    size,
    search,
  )

  if (isPending) {
    return (
      <div className="space-y-2" aria-busy="true" aria-label="Loading preview">
        {Array.from({ length: 8 }).map((_, i) => (
          <Skeleton key={i} className="h-9 w-full" />
        ))}
      </div>
    )
  }
  if (isError) return <ErrorState message={error.message} onRetry={() => void refetch()} />

  const first = data.total_rows === 0 ? 0 : (data.page - 1) * data.page_size + 1
  const last = Math.min(data.page * data.page_size, data.total_rows)

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center gap-3">
        <div className="relative max-w-sm min-w-48 flex-1">
          <Search className="absolute top-2.5 left-3 size-4 text-muted-foreground" />
          <Input
            value={input}
            onChange={(e) => setInput(e.target.value)}
            placeholder="Search all columns…"
            aria-label="Search rows"
            className="pl-9"
          />
        </div>
        <div className="w-32">
          <Select
            value={size}
            onChange={(e) => {
              setSize(Number(e.target.value))
              setPage(1)
            }}
            aria-label="Rows per page"
          >
            {PAGE_SIZES.map((s) => (
              <option key={s} value={s}>
                {s} rows
              </option>
            ))}
          </Select>
        </div>
        <p className="text-sm text-muted-foreground" aria-live="polite">
          {data.total_rows === 0
            ? search
              ? `No rows match “${search}”.`
              : 'No data rows.'
            : `Rows ${first.toLocaleString()}–${last.toLocaleString()} of ${data.total_rows.toLocaleString()}${
                search ? ' matching' : ''
              }`}
        </p>
      </div>

      {data.is_truncated && (
        <p
          role="status"
          className="rounded-md border border-warning/40 bg-warning/10 px-3 py-2 text-sm"
        >
          This worksheet is larger than the processing limit. Only the analysed rows are counted.
        </p>
      )}

      {data.rows.length === 0 ? (
        <p className="rounded-lg border border-dashed px-4 py-10 text-center text-sm text-muted-foreground">
          {search
            ? 'No rows match your search.'
            : 'This worksheet has no data rows below the header.'}
        </p>
      ) : (
        <div
          className={`overflow-x-auto rounded-lg border ${isPlaceholderData ? 'opacity-60' : ''}`}
        >
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead className="w-16 text-right">Row</TableHead>
                {data.columns.map((c) => (
                  <TableHead
                    key={c.id}
                    title={`${c.column_reference} · ${typeLabel(c.inferred_type)}`}
                  >
                    {c.display_name}
                  </TableHead>
                ))}
              </TableRow>
            </TableHeader>
            <TableBody>
              {data.rows.map((r) => (
                <TableRow key={r.row_number}>
                  <TableCell className="text-right text-xs text-muted-foreground">
                    {r.row_number}
                  </TableCell>
                  {r.values.map((v, i) => {
                    const text = formatCell(v, data.columns[i]?.inferred_type ?? 'text')
                    const numeric = ['integer', 'decimal', 'currency', 'percentage'].includes(
                      data.columns[i]?.inferred_type ?? '',
                    )
                    return (
                      <TableCell
                        key={i}
                        className={`max-w-xs truncate ${numeric ? 'text-right tabular-nums' : ''}`}
                        title={text}
                      >
                        {v === null ? <span className="text-muted-foreground/50">—</span> : text}
                      </TableCell>
                    )
                  })}
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </div>
      )}

      {data.total_pages > 1 && (
        <div className="flex items-center justify-end gap-2">
          <span className="text-sm text-muted-foreground">
            Page {data.page} of {data.total_pages}
          </span>
          <Button
            variant="outline"
            size="sm"
            disabled={page <= 1}
            onClick={() => setPage((p) => p - 1)}
          >
            <ChevronLeft /> Previous
          </Button>
          <Button
            variant="outline"
            size="sm"
            disabled={page >= data.total_pages}
            onClick={() => setPage((p) => p + 1)}
          >
            Next <ChevronRight />
          </Button>
        </div>
      )}
    </div>
  )
}
