import { Badge } from '@/components/ui/badge'

/** Honest feature-state label: shows which development phase delivers a feature. */
export function AvailabilityBadge({ phase }: { phase: string }) {
  return <Badge variant="warning">Coming in {phase}</Badge>
}
