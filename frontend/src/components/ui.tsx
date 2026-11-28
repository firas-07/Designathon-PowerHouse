import { useIsFetching, useIsMutating } from '@tanstack/react-query'
import { AlertTriangle, CheckCircle2, FileText, Loader2, Sparkles, X } from 'lucide-react'
import { useEffect, type ReactNode } from 'react'

import type { Cite, Conf, Coverage, ReviewStatus, Sev } from '../api/types'
import { BAND_CLASS, SEV_CLASS, SEV_LABEL, STATUS_CLASS, STATUS_LABEL, splitQuote, wordDiff } from '../lib'

export const SevChip = ({ sev }: { sev: Sev }) => <span className={`chip ${SEV_CLASS[sev]}`}>{SEV_LABEL[sev]}</span>
/** `greenApproved`: show Approved in dark green (approved palette exception, Policy Updates only; see hexaware-ui). */
export const StatusChip = ({ status, greenApproved = false }: { status: ReviewStatus; greenApproved?: boolean }) => (
  <span className={`chip ${greenApproved && status === 'approved' ? 'st-ok' : STATUS_CLASS[status]}`}>{STATUS_LABEL[status]}</span>
)
export const ConfChip = ({ conf, why }: { conf: Conf; why?: string }) => (
  <span className={`chip ${BAND_CLASS[conf.band]}`} title={why || undefined}>{conf.band} {conf.value.toFixed(2)}</span>
)
export function CovChip({ cov, outdated }: { cov: Coverage; outdated?: boolean }) {
  const map = { full: ['st-a', 'Full'], partial: ['st-p', 'Partial'], none: ['st-r', 'Missing'] } as const
  return <span className={`chip ${map[cov][0]}`}>{outdated ? 'Outdated' : map[cov][1]}</span>
}
export const AiLabel = ({ text = 'AI draft — pending review' }: { text?: string }) => (
  <span className="ai"><Sparkles className="i i-sm" aria-hidden />{text}</span>
)
export function CiteChip({ cite, onClick }: { cite: Cite; onClick?: () => void }) {
  const inner = (<><FileText className="i i-sm" aria-hidden />{cite.label}</>)
  return onClick ? <button type="button" className="cite" onClick={onClick}>{inner}</button> : <span className="cite" style={{ cursor: 'default' }}>{inner}</span>
}
export const Verified = ({ ok }: { ok: boolean }) =>
  ok ? <span className="ok"><CheckCircle2 className="i i-sm" aria-hidden />Citation verified</span>
     : <span className="unv"><AlertTriangle className="i i-sm" aria-hidden />Unverified citation</span>
export const Due = ({ date, rel, overdue }: { date: string; rel?: string; overdue?: boolean }) => (
  <span className={`due ${overdue ? 'overdue' : ''}`}>{date}{rel ? <> <span>{rel}</span></> : null}</span>
)

export function PageHeader({ title, sub, children }: { title: string; sub?: ReactNode; children?: ReactNode }) {
  return (
    <div className="ph">
      <div className="ph-t"><h1>{title}</h1>{sub ? <p>{sub}</p> : null}</div>
      {children ? <div className="row ph-a">{children}</div> : null}
    </div>
  )
}
export const Spin = () => <Loader2 className="i spin" aria-hidden />
export const Loading = ({ label = 'Loading…' }: { label?: string }) => (
  <div className="card card-b col muted" role="status" style={{ alignItems: 'center', justifyContent: 'center', gap: 10, minHeight: 160 }}>
    <Loader2 className="spin" style={{ width: 32, height: 32, color: '#3C2CDA' }} aria-hidden />{label}
  </div>
)
/** Thin brand-coloured bar at the top of the window while anything is loading or saving. */
export function GlobalProgress() {
  const busy = useIsFetching() + useIsMutating() > 0
  return busy ? <div className="gprog" role="progressbar" aria-label="Loading" aria-busy="true"><span /></div> : null
}
export const ErrorBox = ({ error, retry }: { error: unknown; retry?: () => void }) => (
  <div className="card card-b col" role="alert" style={{ borderColor: '#DA2D2C' }}>
    <div className="row"><AlertTriangle className="i" style={{ color: '#DA2D2C' }} aria-hidden /><strong style={{ fontWeight: 500 }}>Something went wrong</strong></div>
    <span className="muted">{error instanceof Error ? error.message : String(error)}</span>
    {retry ? <div><button className="btn btn-g btn-sm" onClick={retry}>Retry</button></div> : null}
  </div>
)
export const Empty = ({ title, children }: { title: string; children?: ReactNode }) => (
  <div className="card card-b col" style={{ alignItems: 'center', textAlign: 'center', padding: 40 }}>
    <CheckCircle2 className="i i-lg" style={{ color: '#3C2CDA' }} aria-hidden />
    <h2 className="ct">{title}</h2>
    {children ? <div className="muted">{children}</div> : null}
  </div>
)

export function Drawer({ title, sub, onClose, children }: { title: string; sub?: string; onClose: () => void; children: ReactNode }) {
  useEffect(() => {  // freeze the page behind the drawer, so only the drawer scrolls (no double scrollbar)
    // Only <html>: putting overflow:hidden on <body> too makes the sticky sidebar lose its position when the page is scrolled.
    const h = document.documentElement.style.overflow
    document.documentElement.style.overflow = 'hidden'
    return () => { document.documentElement.style.overflow = h }
  }, [])
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => { if (e.key === 'Escape') onClose() }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [onClose])
  return (
    <>
      <div className="scrim" onClick={onClose} aria-hidden />
      <aside className="drawer" aria-label={title}>
        <div className="card-h" style={{ position: 'sticky', top: 0, background: '#fff', zIndex: 1 }}>
          <div className="col" style={{ gap: 2 }}>{sub ? <span className="lbl">{sub}</span> : null}<span className="mf" style={{ fontWeight: 500, fontSize: 16, color: '#07125E' }}>{title}</span></div>
          <button className="btn btn-g btn-sm" onClick={onClose} aria-label="Close" style={{ width: 32, padding: 0 }}><X className="i" /></button>
        </div>
        <div className="card-b col" style={{ gap: 16 }}>{children}</div>
      </aside>
    </>
  )
}

/** Clause text with the AI's quoted sentence highlighted (hexaware canary). */
export function ClauseText({ text, quote }: { text: string; quote: string }) {
  const parts = splitQuote(text, quote)
  return (
    <p style={{ margin: 0, fontSize: 15, lineHeight: 1.75 }}>
      {parts ? <>{parts[0]}<mark>{parts[1]}</mark>{parts[2]}</> : text}
    </p>
  )
}

export function Redline({ before, after }: { before: string; after: string }) {
  return (
    <p style={{ margin: 0, lineHeight: 1.8, fontSize: 15 }}>
      {wordDiff(before, after).map((p, i) => p.kind === 'del' ? <del key={i}>{p.t}</del> : p.kind === 'ins' ? <ins key={i}>{p.t}</ins> : <span key={i}>{p.t}</span>)}
    </p>
  )
}

const STEPS = ['Ingested', 'Applicability', 'Obligations', 'Mapping', 'Gaps', 'Drafts']
export function Stepper({ step, running }: { step: number; running: boolean }) {
  return (
    <div className="stepper">
      {STEPS.map((label, i) => {
        const done = step > i || (!running && step >= STEPS.length)
        const act = running && step === i
        return (
          <div className="row" style={{ gap: 8 }} key={label}>
            <div className={`step ${done ? 'done' : act ? 'act' : ''}`}>
              <span className="dot">{done ? <CheckCircle2 className="i i-sm" aria-hidden /> : act ? <Loader2 className="i i-sm spin" aria-hidden /> : <span style={{ fontSize: 11 }}>{i + 1}</span>}</span>
              {label}
            </div>
            {i < STEPS.length - 1 ? <span className="sep" aria-hidden /> : null}
          </div>
        )
      })}
    </div>
  )
}

/** 10-per-page pager with "Showing 1–10 of 116", Prev / numbered pages / Next. */
export function Pager({ page, pageSize, total, onPage }: { page: number; pageSize: number; total: number; onPage: (p: number) => void }) {
  const pages = Math.max(1, Math.ceil(total / pageSize))
  if (total <= pageSize) return null
  const from = (page - 1) * pageSize + 1
  const to = Math.min(total, page * pageSize)
  const nums: (number | '…')[] = []
  for (let p = 1; p <= pages; p++) {
    if (p === 1 || p === pages || Math.abs(p - page) <= 1) nums.push(p)
    else if (nums[nums.length - 1] !== '…') nums.push('…')
  }
  return (
    <nav className="pager" aria-label="Pagination">
      <span className="small muted">Showing {from}–{to} of {total}</span>
      <div className="row" style={{ gap: 4 }}>
        <button className="btn btn-g btn-sm" disabled={page <= 1} onClick={() => onPage(page - 1)}>Previous</button>
        {nums.map((n, i) => n === '…' ? <span key={`e${i}`} className="muted" style={{ padding: '0 4px' }}>…</span>
          : <button key={n} className={`btn btn-sm ${n === page ? 'btn-p' : 'btn-g'}`} aria-current={n === page ? 'page' : undefined} aria-label={`Page ${n}`} onClick={() => onPage(n)}>{n}</button>)}
        <button className="btn btn-g btn-sm" disabled={page >= pages} onClick={() => onPage(page + 1)}>Next</button>
      </div>
    </nav>
  )
}
