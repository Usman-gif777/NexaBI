import { useMemo, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { ArrowLeft, Calculator, Database } from 'lucide-react'
import { EmptyState } from '@/components/common/empty-state'
import { ErrorState } from '@/components/common/error-state'
import { PageHeader } from '@/components/common/page-header'
import { Button } from '@/components/ui/button'
import { Skeleton } from '@/components/ui/skeleton'
import { TabList } from '@/components/ui/tabs'
import { AggregationBuilder } from '@/features/calculations/aggregation-builder'
import { useFieldCatalog, useKpis } from '@/features/calculations/api'
import { FieldCatalogPanel } from '@/features/calculations/field-catalog'
import { KpiBuilder } from '@/features/calculations/kpi-builder'
import { MeasureBuilder } from '@/features/calculations/measure-builder'
import { ResultsPanel, type ResultState } from '@/features/calculations/results-panel'
import { toOptions } from '@/features/calculations/utils'
import { useCalcWorksheet } from '@/features/calculations/api'

const TABS = [
  { value: 'fields', label: 'Field catalog' },
  { value: 'aggregate', label: 'Aggregation' },
  { value: 'measures', label: 'Measures' },
  { value: 'kpis', label: 'KPIs' },
]

export function CalculationWorkspacePage() {
  const { worksheetId = '' } = useParams()
  const ws = useCalcWorksheet(worksheetId)
  const catalog = useFieldCatalog(worksheetId)
  const kpis = useKpis(worksheetId)
  const [tab, setTab] = useState('fields')
  const [result, setResult] = useState<ResultState>({ pending: false, error: null, result: null })

  const options = useMemo(
    () => (catalog.data ? toOptions(catalog.data.fields, catalog.data.measures) : []),
    [catalog.data],
  )
  const back = ws.data ? `/data-sources/${ws.data.data_source_id}` : '/data-sources'

  return (
    <div className="space-y-6">
      <Button asChild variant="ghost" size="sm" className="-ml-2">
        <Link to={back}>
          <ArrowLeft /> Back to Data Explorer
        </Link>
      </Button>
      <PageHeader
        title="Calculation Workspace"
        description={
          catalog.data
            ? `${catalog.data.worksheet_name} · ${catalog.data.data_source_filename} · ${catalog.data.total_rows.toLocaleString()} rows. One worksheet at a time; every result is calculated by the engine from the file data.`
            : 'Define aggregations, measures and KPIs on one worksheet.'
        }
      />

      {(catalog.isPending || ws.isPending) && (
        <Skeleton className="h-72 w-full" aria-label="Loading calculation workspace" />
      )}
      {catalog.isError && (
        <ErrorState
          title="Cannot open the calculation workspace"
          message={catalog.error.message}
          onRetry={() => void catalog.refetch()}
        />
      )}

      {catalog.isSuccess && catalog.data.status !== 'processed' && (
        <EmptyState
          icon={Database}
          title="This worksheet has no data to calculate on"
          description={`The worksheet status is “${catalog.data.status}”. Process a worksheet with data in the Data Explorer first.`}
        />
      )}

      {catalog.isSuccess && catalog.data.status === 'processed' && (
        <>
          {catalog.data.warnings.length > 0 && (
            <ul aria-label="Worksheet warnings" className="space-y-1.5">
              {catalog.data.warnings.map((w) => (
                <li
                  key={w}
                  role="alert"
                  className="rounded-md border border-warning/40 bg-warning/10 px-3 py-2 text-sm"
                >
                  {w}
                </li>
              ))}
            </ul>
          )}
          <div className="grid gap-6 xl:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]">
            <div className="min-w-0 space-y-4 rounded-xl border bg-card p-4 shadow-card">
              <div className="-mx-1 overflow-x-auto px-1">
                <TabList tabs={TABS} value={tab} onChange={setTab} label="Calculation tools" />
              </div>
              <div role="tabpanel" id={`panel-${tab}`} aria-labelledby={`tab-${tab}`}>
                {tab === 'fields' &&
                  (catalog.data.fields.length === 0 ? (
                    <EmptyState
                      icon={Calculator}
                      title="No fields"
                      description="This worksheet has no columns."
                    />
                  ) : (
                    <FieldCatalogPanel catalog={catalog.data} />
                  ))}
                {tab === 'aggregate' && (
                  <AggregationBuilder
                    worksheetId={worksheetId}
                    options={options}
                    onResult={setResult}
                  />
                )}
                {tab === 'measures' && (
                  <MeasureBuilder worksheetId={worksheetId} measures={catalog.data.measures} />
                )}
                {tab === 'kpis' && (
                  <>
                    {kpis.isError && (
                      <ErrorState
                        message={kpis.error.message}
                        onRetry={() => void kpis.refetch()}
                      />
                    )}
                    {kpis.isPending && (
                      <Skeleton className="h-24 w-full" aria-label="Loading KPIs" />
                    )}
                    {kpis.isSuccess && (
                      <KpiBuilder
                        worksheetId={worksheetId}
                        options={options}
                        kpis={kpis.data.items}
                        onResult={setResult}
                      />
                    )}
                  </>
                )}
              </div>
            </div>
            <div className="min-w-0">
              <ResultsPanel state={result} />
            </div>
          </div>
        </>
      )}
    </div>
  )
}
