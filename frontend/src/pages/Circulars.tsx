import { useQuery } from '@tanstack/react-query'
import { Check, Eye, LayoutGrid, List, Upload } from 'lucide-react'
import { useState } from 'react'
import { Link } from 'react-router-dom'

import { api } from '../api/client'
import type { CircularRow } from '../api/types'
import { CircularsTable } from '../components/CircularsTable'
import { DeleteCircular } from '../components/DeleteCircular'
import { regColor } from '../components/regColor'
import { ErrorBox, Loading, PageHeader } from '../components/ui'
import { fmtDate } from '../lib'

const ST: Record<string, string> = { Reviewed: 'st-a', 'In review': 'st-p', 'Awaiting review': 'st-p', Analysing: 'st-e', Error: 'st-r', 'Not analysed': 'st-n', 'Applicability check': 'st-n' }

function NoticeCard({ r }: { r: CircularRow }) {
  const pct = r.obligations ? Math.round((r.approved / r.obligations) * 100) : 0
  const tiles = [['c', 'Critical', r.gaps.critical], ['h', 'High', r.gaps.high], ['m', 'Medium', r.gaps.medium], ['l', 'Low', r.gaps.low]] as const
  return (
    <article className="nc" style={{ '--reg': regColor(r.regulator) } as React.CSSProperties}>
      <div className="nc-body">
        <div className="row" style={{ justifyContent: 'space-between' }}>
          <span className={`reg reg-${r.regulator.toLowerCase()}`}>{r.regulator}</span>
          <span className={`chip nt-st ${ST[r.status_label] ?? 'st-n'}`}>{r.status_label}</span>
        </div>
        <Link to={`/circulars/${r.id}`} className="nc-title clamp2" title={r.title}>{r.title}</Link>
        <span className="small muted nc-ref">{r.reference_no}{r.issue_date ? ` · issued ${fmtDate(r.issue_date)}` : ''}</span>
        <div className="nc-prog">
          <div className="row" style={{ justifyContent: 'space-between' }}><span><b className="nc-big">{r.obligations || '—'}</b> <span className="small muted">obligations</span></span><span className={`small ${pct === 100 ? 'nc-done' : 'muted'}`}>{pct === 100 ? <><Check className="i i-sm" aria-hidden />All approved</> : `${r.approved} approved · ${pct}%`}</span></div>
          <div className="bar nt-bar"><div style={{ width: `${pct}%`, background: pct === 100 ? 'var(--ok)' : '#3C2CDA' }} /></div>
        </div>
        <div className="nc-gaps" aria-label="Gaps by severity">
          {tiles.map(([k, l, n]) => <div key={k} className={`nc-gap g-${k} ${n === 0 ? 'zero' : ''}`}><span className="nc-gap-n">{n}</span><span className="nc-gap-l">{l}</span></div>)}
        </div>
        <div className="row nc-foot">
          <Link className="btn btn-p btn-sm" to={`/circulars/${r.id}`}><Eye className="i i-sm" aria-hidden />View details</Link>
          {r.status_label !== 'Analysing' && <DeleteCircular id={r.id} title={r.title} />}
        </div>
      </div>
    </article>
  )
}

export default function Circulars() {
  const q = useQuery({ queryKey: ['circulars'], queryFn: () => api.get<CircularRow[]>('/api/circulars'), refetchInterval: 10000 })
  const [reg, setReg] = useState('all')
  const [term, setTerm] = useState('')
  const [view, setViewState] = useState<'cards' | 'table'>(() => { try { return localStorage.getItem('hg.noticeView') === 'table' ? 'table' : 'cards' } catch { return 'cards' } })
  const setView = (v: 'cards' | 'table') => { setViewState(v); try { localStorage.setItem('hg.noticeView', v) } catch { /* ignore */ } }
  const rows = q.data ?? []
  const regs = Array.from(new Set(rows.map((r) => r.regulator)))
  const shown = rows.filter((r) => (reg === 'all' || r.regulator === reg) && (!term.trim() || `${r.title} ${r.reference_no}`.toLowerCase().includes(term.trim().toLowerCase())))
  const sum = (f: (r: CircularRow) => number) => rows.reduce((a, r) => a + f(r), 0)
  const stats: { label: string; value: number; sub: string; tone: string }[] = [
    { label: 'Compliance notices', value: rows.length, sub: `${regs.length} regulator${regs.length === 1 ? '' : 's'}`, tone: 'blue' },
    { label: 'Awaiting your review', value: sum((r) => r.pending_review), sub: 'AI findings to approve', tone: 'honey' },
    { label: 'Obligations approved', value: sum((r) => r.approved), sub: `of ${sum((r) => r.obligations)} extracted`, tone: 'electric' },
    { label: 'Critical gaps', value: sum((r) => r.gaps.critical), sub: `${sum((r) => r.gaps.high)} high · ${sum((r) => r.gaps.medium)} medium`, tone: sum((r) => r.gaps.critical) ? 'alert' : 'electric' },
  ]
  return (
    <div className="ncp">
      <PageHeader title="Compliance Notice" sub="Regulator documents ingested into Hexa Guard. Open one to see its obligations, each with its source clause.">
        <Link className="btn btn-p" to="/upload"><Upload className="i" aria-hidden />Upload Compliance Notice</Link>
      </PageHeader>
      <section className="kpis" aria-label="Summary">
        {stats.map((s) => (
          <div key={s.label} className="card kpi"><span className="lbl">{s.label}</span><span className={`n ${s.tone === 'alert' ? 'kpi-red' : ''}`}>{s.value}</span><span className="small muted">{s.sub}</span></div>
        ))}
      </section>
      {q.isPending ? <Loading /> : q.isError ? <ErrorBox error={q.error} retry={() => void q.refetch()} /> : (
        <>
          <div className="row nt-filter" role="group" aria-label="Filter by regulator">
            <button className={`btn btn-sm ${reg === 'all' ? 'btn-p' : 'btn-g'}`} onClick={() => setReg('all')}>All ({rows.length})</button>
            {regs.map((r) => (
              <button key={r} className={`btn btn-sm nt-regbtn ${reg === r ? 'on' : ''}`} style={{ '--reg': regColor(r) } as React.CSSProperties} onClick={() => setReg(r)}><span className="nt-dot" aria-hidden />{r} ({rows.filter((x) => x.regulator === r).length})</button>
            ))}
            <input className="in" style={{ maxWidth: 280, marginLeft: 'auto' }} placeholder="Search by title or reference" aria-label="Search notices" value={term} onChange={(e) => setTerm(e.target.value)} />
            <div className="seg" role="group" aria-label="View">
              <button className={view === 'cards' ? 'on' : ''} onClick={() => setView('cards')} aria-label="Card view" title="Card view"><LayoutGrid className="i i-sm" aria-hidden /></button>
              <button className={view === 'table' ? 'on' : ''} onClick={() => setView('table')} aria-label="Table view" title="Table view"><List className="i i-sm" aria-hidden /></button>
            </div>
          </div>
          {shown.length === 0 ? <section className="card card-b muted">No notices match.</section>
            : view === 'cards' ? <div className="nc-grid">{shown.map((r) => <NoticeCard key={r.id} r={r} />)}</div>
              : <section className="card"><CircularsTable rows={shown} canDelete /></section>}
        </>
      )}
    </div>
  )
}
