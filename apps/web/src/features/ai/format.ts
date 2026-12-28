/** Cost is a Decimal string; sub-cent amounts stay visible. Always labelled as an estimate by callers. */
export function usd(value: string | null | undefined): string {
  if (value == null) return '—'
  const n = Number(value)
  if (n === 0) return '$0.00'
  return n < 0.01 ? `$${n.toFixed(6)}` : `$${n.toFixed(2)}`
}
