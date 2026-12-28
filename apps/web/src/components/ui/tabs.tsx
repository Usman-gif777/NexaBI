import { cn } from '@/lib/utils'

export interface TabItem {
  value: string
  label: string
  badge?: number
}

/** Accessible tab list. Panels are rendered by the caller, keyed on `value`. */
export function TabList({
  tabs,
  value,
  onChange,
  label,
}: {
  tabs: TabItem[]
  value: string
  onChange: (value: string) => void
  label: string
}) {
  return (
    <div role="tablist" aria-label={label} className="flex gap-1 border-b">
      {tabs.map((tab) => {
        const selected = tab.value === value
        return (
          <button
            key={tab.value}
            type="button"
            role="tab"
            id={`tab-${tab.value}`}
            aria-selected={selected}
            aria-controls={`panel-${tab.value}`}
            onClick={() => onChange(tab.value)}
            className={cn(
              '-mb-px flex items-center gap-2 border-b-2 px-4 py-2.5 text-sm font-medium transition-colors',
              selected
                ? 'border-primary text-foreground'
                : 'border-transparent text-muted-foreground hover:text-foreground',
            )}
          >
            {tab.label}
            {tab.badge !== undefined && (
              <span className="rounded-full bg-muted px-2 py-0.5 text-xs text-muted-foreground">
                {tab.badge}
              </span>
            )}
          </button>
        )
      })}
    </div>
  )
}
