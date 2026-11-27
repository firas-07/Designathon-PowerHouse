import type { AuditRow, ReviewStatus, Sev } from './api/types'

const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']
export function fmtDate(iso?: string | null): string {
  if (!iso) return '—'
  const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(iso)
  if (!m) return iso
  return `${Number(m[3])} ${MONTHS[Number(m[2]) - 1]} ${m[1]}`
}
export function fmtTs(iso: string): string {
  const d = new Date(iso)
  if (Number.isNaN(d.getTime())) return iso
  return `${d.getDate()} ${MONTHS[d.getMonth()]} ${String(d.getHours()).padStart(2, '0')}:${String(d.getMinutes()).padStart(2, '0')}:${String(d.getSeconds()).padStart(2, '0')}`
}
export const fmtSize = (n: number): string => (n < 1024 ? `${n} B` : n < 1 << 20 ? `${Math.round(n / 1024)} KB` : `${(n / (1 << 20)).toFixed(1)} MB`)

export const SEV_LABEL: Record<Sev, string> = { critical: 'Critical', high: 'High', medium: 'Medium', low: 'Low' }
export const SEV_CLASS: Record<Sev, string> = { critical: 'sev-c', high: 'sev-h', medium: 'sev-m', low: 'sev-l' }
export const STATUS_LABEL: Record<ReviewStatus, string> = { pending_review: 'Pending review', approved: 'Approved', edited: 'Edited', rejected: 'Rejected' }
export const STATUS_CLASS: Record<ReviewStatus, string> = { pending_review: 'st-p', approved: 'st-a', edited: 'st-e', rejected: 'st-r' }
export const BAND_CLASS = { High: 'conf-h', Medium: 'conf-m', Low: 'conf-l' } as const
export const TYPE_LABEL: Record<string, string> = {
  reporting: 'Reporting', governance: 'Governance', technical_control: 'Technical control', data_protection: 'Data protection',
  customer_facing: 'Customer facing', record_keeping: 'Record keeping', other: 'Other',
}
export const ACTION_LABEL: Record<string, string> = {
  draft: 'Draft', issued: 'Issued', in_progress: 'In progress', evidence_submitted: 'Evidence submitted', closed: 'Closed', cancelled: 'Cancelled',
}

/** Split `text` into [before, match, after] around `quote`, tolerant of whitespace/quote-style differences. */
export function splitQuote(text: string, quote: string): [string, string, string] | null {
  if (!quote.trim()) return null
  const at = text.indexOf(quote)
  if (at >= 0) return [text.slice(0, at), quote, text.slice(at + quote.length)]
  const words = quote.trim().split(/\s+/).map((w) => w.replace(/[.*+?^${}()|[\]\\]/g, '\\$&'))
  if (words.length < 3) return null
  try {
    const m = new RegExp(words.join('\\s+'), 'i').exec(text)
    if (m) return [text.slice(0, m.index), m[0], text.slice(m.index + m[0].length)]
  } catch {
    /* fall through */
  }
  return null
}

export interface DiffPart { t: string; kind: 'same' | 'del' | 'ins' }
/** Word-level diff (LCS) for the policy redline. */
export function wordDiff(before: string, after: string): DiffPart[] {
  const a = before.split(/(\s+)/).filter(Boolean)
  const b = after.split(/(\s+)/).filter(Boolean)
  const n = a.length
  const m = b.length
  const dp: number[][] = Array.from({ length: n + 1 }, () => new Array<number>(m + 1).fill(0))
  for (let i = n - 1; i >= 0; i--) for (let j = m - 1; j >= 0; j--) dp[i][j] = a[i] === b[j] ? dp[i + 1][j + 1] + 1 : Math.max(dp[i + 1][j], dp[i][j + 1])
  const out: DiffPart[] = []
  const push = (t: string, kind: DiffPart['kind']) => {
    const last = out[out.length - 1]
    if (last && last.kind === kind) last.t += t
    else out.push({ t, kind })
  }
  let i = 0
  let j = 0
  while (i < n && j < m) {
    if (a[i] === b[j]) { push(a[i], 'same'); i++; j++ }
    else if (dp[i + 1][j] >= dp[i][j + 1]) { push(a[i], 'del'); i++ }
    else { push(b[j], 'ins'); j++ }
  }
  while (i < n) push(a[i++], 'del')
  while (j < m) push(b[j++], 'ins')
  return out
}

export function auditCsv(rows: AuditRow[]): string {
  const esc = (v: unknown) => `"${String(v ?? '').replace(/"/g, '""')}"`
  const head = ['id', 'time', 'actor', 'action', 'entity', 'circular', 'model', 'prompt_version', 'comment', 'before', 'after', 'hash']
  const lines = rows.map((r) => [r.id, r.ts, r.actor_name, r.action, r.entity_id, r.circular_id, r.model, r.prompt_version, r.comment, JSON.stringify(r.before), JSON.stringify(r.after), r.hash].map(esc).join(','))
  return [head.join(','), ...lines].join('\n')
}
export function downloadText(name: string, text: string, mime = 'text/csv'): void {
  const url = URL.createObjectURL(new Blob([text], { type: mime }))
  const a = document.createElement('a')
  a.href = url
  a.download = name
  a.click()
  URL.revokeObjectURL(url)
}
