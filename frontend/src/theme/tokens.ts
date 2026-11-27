// Semantic mappings from the hexaware-ui skill. Use these, never raw hex values.

export type Severity = 'critical' | 'high' | 'medium' | 'low'
export type ReviewStatus = 'pending_review' | 'approved' | 'edited' | 'rejected'
export type Coverage = 'full' | 'partial' | 'none'

export const severityClass: Record<Severity, string> = {
  critical: 'bg-hx-error text-hx-snow',
  high: 'bg-hx-honey text-hx-black',
  medium: 'bg-hx-canary text-hx-black',
  low: 'bg-hx-silver text-hx-snow',
}

export const reviewStatusClass: Record<ReviewStatus, string> = {
  pending_review: 'bg-hx-honey/15 text-hx-black border border-hx-honey',
  approved: 'bg-hx-electric/15 text-hx-black border border-hx-electric',
  edited: 'bg-hx-bright/10 text-hx-black border border-hx-bright',
  rejected: 'bg-hx-error/10 text-hx-error border border-hx-error',
}

export const coverageClass: Record<Coverage, string> = {
  full: 'bg-hx-electric/15 text-hx-black border border-hx-electric',
  partial: 'bg-hx-honey/15 text-hx-black border border-hx-honey',
  none: 'bg-hx-error/10 text-hx-error border border-hx-error',
}

export function confidenceBand(c: number): { label: 'High' | 'Medium' | 'Low'; className: string } {
  if (c >= 0.8) return { label: 'High', className: 'text-hx-blue border-hx-blue' }
  if (c >= 0.6) return { label: 'Medium', className: 'text-hx-honey border-hx-honey' }
  return { label: 'Low', className: 'text-hx-error border-hx-error' }
}
