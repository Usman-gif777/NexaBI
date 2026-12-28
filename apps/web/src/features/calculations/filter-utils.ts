import type { FilterCondition, FilterGroup } from '@/features/calculations/types'

export interface DraftCondition {
  key: number
  cond: Partial<FilterCondition>
}

export function toFilterGroup(
  logic: 'and' | 'or',
  drafts: DraftCondition[],
): FilterGroup | undefined {
  const done = drafts
    .map((d) => d.cond)
    .filter((c): c is FilterCondition => Boolean(c.field && c.operator))
  return done.length ? { logic, conditions: done } : undefined
}
