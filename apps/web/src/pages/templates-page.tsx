import { useState } from 'react'
import {
  Boxes,
  Cog,
  Landmark,
  Megaphone,
  ShoppingCart,
  Users,
  LayoutTemplate,
  type LucideIcon,
} from 'lucide-react'
import { PageHeader } from '@/components/common/page-header'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card } from '@/components/ui/card'
import { useDashboardTemplates, type DashboardTemplate } from '@/features/templates/api'
import { TemplateDialog } from '@/features/templates/template-dialog'

const ICONS: Record<string, LucideIcon> = {
  'shopping-cart': ShoppingCart,
  landmark: Landmark,
  megaphone: Megaphone,
  boxes: Boxes,
  users: Users,
  cog: Cog,
}

export function TemplatesPage() {
  const { data, isLoading, isError } = useDashboardTemplates()
  const [selected, setSelected] = useState<DashboardTemplate | null>(null)

  return (
    <div className="space-y-6">
      <PageHeader
        title="Templates"
        description="Start from a ready-made layout. You choose which of your own columns fills each slot; the dashboard is then built from your data, never from sample numbers."
      />
      {isLoading && <p className="text-sm text-muted-foreground">Loading templates…</p>}
      {isError && <p className="text-sm text-destructive">Templates could not be loaded.</p>}
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
        {(data ?? []).map((t) => {
          const Icon = ICONS[t.icon] ?? LayoutTemplate
          return (
            <Card key={t.id} className="flex flex-col gap-3 p-5">
              <div className="flex items-center gap-3">
                <span className="flex size-10 items-center justify-center rounded-lg bg-primary/10 text-primary">
                  <Icon className="size-5" />
                </span>
                <h2 className="font-semibold">{t.name}</h2>
              </div>
              <p className="text-sm text-muted-foreground">{t.description}</p>
              <div className="flex flex-wrap gap-2">
                <Badge variant="secondary">{t.kpi_count} KPI cards</Badge>
                <Badge variant="secondary">{t.chart_count} charts</Badge>
              </div>
              <p className="text-xs text-muted-foreground">
                Needs:{' '}
                {t.slots
                  .filter((s) => s.required)
                  .map((s) => s.label)
                  .join(', ')}
              </p>
              <Button className="mt-auto" onClick={() => setSelected(t)}>
                Use template
              </Button>
            </Card>
          )
        })}
      </div>
      <TemplateDialog
        key={selected?.id ?? 'none'}
        template={selected}
        onClose={() => setSelected(null)}
      />
    </div>
  )
}
