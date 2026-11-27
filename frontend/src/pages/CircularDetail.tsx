import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { ExternalLink, Eye, FileText } from 'lucide-react'
import { useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'

import { DeleteCircular } from '../components/DeleteCircular'
import { regColor } from '../components/regColor'

import { api, pdfUrl } from '../api/client'
import type { CircularDetail as CD, Obligation } from '../api/types'
import { AiLabel, CiteChip, ClauseText, ConfChip, Drawer, ErrorBox, Loading, Pager, StatusChip, Stepper, Verified, Spin } from '../components/ui'
import { fmtDate, TYPE_LABEL } from '../lib'
import { useToast } from '../toast'

const PAGE_SIZE = 10
const FILTERS = [['all', 'All obligations'], ['pending_review', 'Pending review'], ['approved', 'Approved'], ['edited', 'Edited'], ['rejected', 'Rejected'], ['unverified', 'Unverified citation']] as const

function SourceDrawer({ id, onClose }: { id: string; onClose: () => void }) {
  const q = useQuery({ queryKey: ['obligation', id], queryFn: () => api.get<Obligation>(`/api/obligations/${id}`) })
  const o = q.data
  return (
    <Drawer title={o ? `${o.id} · ${o.cite.clause_ref}` : id} sub="Source clause" onClose={onClose}>
      {q.isPending ? <Loading /> : q.isError ? <ErrorBox error={q.error} /> : o && (
        <>
          <div className="row"><CiteChip cite={o.cite} /><Verified ok={o.cite.verified} /></div>
          <div style={{ border: '1px solid #CBD0E5', borderRadius: 8, overflow: 'hidden' }}>
            <div className="row small muted" style={{ justifyContent: 'space-between', padding: '8px 14px', background: '#F4EFF2', borderBottom: '1px solid #CBD0E5' }}>
              <span>{o.cite.doc}</span><a href={pdfUrl(o.circular_id, o.cite.page)} target="_blank" rel="noreferrer">PDF page {o.cite.page} <ExternalLink className="i i-sm" aria-hidden /></a>
            </div>
            <div style={{ padding: '20px 22px' }}><ClauseText text={o.clause_text ?? o.source_quote} quote={o.source_quote} /></div>
          </div>
          <div className="panel col" style={{ gap: 8 }}>
            <div className="row" style={{ justifyContent: 'space-between' }}><span className="lbl">AI reading</span><ConfChip conf={o.confidence} /></div>
            <span>{o.plain_summary}</span>
            <span className="small muted"><b style={{ fontWeight: 500 }}>Action:</b> {o.action_required}</span>
            <span className="small muted"><b style={{ fontWeight: 500 }}>Timing:</b> {o.deadline_text}</span>
            <span className="small muted">{o.confidence_rationale}</span>
          </div>
          {o.review_status === 'pending_review' ? <AiLabel text="AI draft — pending compliance officer review" /> : <StatusChip status={o.review_status} />}
          <div className="row"><Link className="btn btn-o" to={`/obligations/${o.id}`}>Open mapping</Link><Link className="btn btn-p" to="/review">Review in queue</Link></div>
        </>
      )}
    </Drawer>
  )
}

export default function CircularDetail() {
  const { id = '' } = useParams()
  const nav = useNavigate()
  const qc = useQueryClient()
  const toast = useToast()
  const [filter, setFilter] = useState<(typeof FILTERS)[number][0]>('all')
  const [open, setOpen] = useState<string | null>(null)
  const [page, setPage] = useState(1)
  const q = useQuery({
    queryKey: ['circular', id], queryFn: () => api.get<CD>(`/api/circulars/${id}`),
    refetchInterval: (s) => (s.state.data?.status === 'processing' ? 3000 : false),
  })
  const rerun = useMutation({
    mutationFn: (force: boolean) => api.post(`/api/circulars/${id}/analyse?force=${force}`),
    onSuccess: () => { void qc.invalidateQueries({ queryKey: ['circular', id] }); toast('Analysis started. This page updates as it runs.') },
    onError: (e) => toast(e instanceof Error ? e.message : 'Failed', 'error'),
  })
  if (q.isPending) return <Loading />
  if (q.isError) return <ErrorBox error={q.error} retry={() => void q.refetch()} />
  const c = q.data
  const rows = c.obligation_list.filter((o) => filter === 'all' ? true : filter === 'unverified' ? !o.cite.verified : o.review_status === filter)
  const count = (f: string) => f === 'all' ? c.obligation_list.length : f === 'unverified' ? c.obligation_list.filter((o) => !o.cite.verified).length : c.obligation_list.filter((o) => o.review_status === f).length
  const safePage = Math.min(page, Math.max(1, Math.ceil(rows.length / PAGE_SIZE)))
  const pageRows = rows.slice((safePage - 1) * PAGE_SIZE, safePage * PAGE_SIZE)
  const canRun = ['new', 'error', 'not_applicable'].includes(c.status)
  return (
    <div className="ncp" style={{ '--reg': regColor(c.regulator) } as React.CSSProperties}>
      <section className="nc-hero cd-hero">
        <div className="nc-hero-t">
          <div className="row" style={{ gap: 8, marginBottom: 12 }}>
            <span className={`reg reg-${c.regulator.toLowerCase()}`}>{c.regulator}</span>
            <span className="chip nt-st st-e">{c.status_label}</span>
          </div>
          <h1>{c.title}</h1>
          <p>{c.reference_no} · issued {fmtDate(c.issue_date)} · effective {c.effective_date ? fmtDate(c.effective_date) : 'not fixed in the document'}</p>
        </div>
        <div className="row cd-hero-actions">
          <a className="btn nc-hero-btn" href={pdfUrl(c.id)} target="_blank" rel="noreferrer">View PDF</a>
          {canRun && <button className="btn nc-hero-btn" disabled={rerun.isPending} onClick={() => rerun.mutate(c.status === 'not_applicable')}>{rerun.isPending && <Spin />}{c.status === 'error' ? 'Try again' : 'Analyse'}</button>}
          {c.status !== 'processing' && <DeleteCircular id={c.id} title={c.title} label="Delete" onDeleted={() => nav('/circulars')} />}
          <Link className="btn nc-hero-btn2" to="/review">Review {c.pending_review} pending</Link>
        </div>
        <div className="nc-hero-stats">
          {([['Obligations', c.obligations, 'blue'], ['Pending review', c.pending_review, c.pending_review ? 'honey' : 'electric'], ['Approved', c.approved, 'electric'], ['Citations verified', `${c.obligation_list.filter((o) => o.cite.verified).length}/${c.obligations}`, c.obligation_list.some((o) => !o.cite.verified) ? 'alert' : 'electric']] as const).map(([l, v, tone]) => (
            <div key={l} className={`nc-hs tone-${tone}`}><span className="nc-hs-n">{v}</span><span className="nc-hs-l">{l}</span></div>
          ))}
        </div>
      </section>
      {c.status === 'processing' && (
        <section className="card" aria-live="polite">
          <div className="card-h"><h2 className="ct">Analysis running</h2><span className="small muted row" style={{ gap: 6 }}><Spin />Step {Math.min(c.progress_step + 1, 6)} of 6</span></div>
          <div className="card-b col" style={{ gap: 16 }}>
            <Stepper step={c.progress_step} running />
            <div className="panel col" style={{ gap: 6, fontSize: 13 }}>
              {c.progress_log.length ? c.progress_log.map((l, i) => <div className="row" style={{ gap: 10 }} key={i}><span className="muted" style={{ fontVariantNumeric: 'tabular-nums' }}>{l.t}</span><span>{l.text}</span></div>) : <span className="muted">Starting…</span>}
            </div>
            <p className="small muted" style={{ margin: 0 }}>The AI is working on the server. This page updates by itself, and you can leave it and come back.</p>
          </div>
        </section>
      )}
      {c.status === 'error' && <div className="card card-b" role="alert" style={{ borderColor: '#DA2D2C' }}>{c.error}</div>}
      <section className="card card-b col cd-sum" style={{ gap: 12 }}>
        <div className="row" style={{ justifyContent: 'space-between', alignItems: 'center' }}><h2 className="ct">What changed, in plain English</h2><AiLabel text="AI draft — pending compliance officer review" /></div>
        <p style={{ margin: 0, fontSize: 15, lineHeight: 1.7 }}>{c.plain_summary || 'The summary appears once the circular has been analysed.'}</p>
        {c.applicability_reason && <div className="panel small" style={{ lineHeight: 1.55 }}><b style={{ fontWeight: 500 }}>Applies to us?</b> {c.applicability_reason}</div>}
        {c.note && <span className="small muted">Source: {c.note}</span>}
      </section>
      <div className="row" role="group" aria-label="Filter obligations" style={{ gap: 8 }}>
        {FILTERS.map(([k, label]) => (
          <button key={k} className={`btn btn-sm ${filter === k ? 'btn-p' : 'btn-g'}`} onClick={() => { setFilter(k); setPage(1) }}>{label} ({count(k)})</button>
        ))}
      </div>
      <section className="card">
        <div className="card-h"><h2 className="ct">Obligations</h2><span className="small muted">{rows.length} shown · click View to see the source clause</span></div>
        {rows.length === 0 ? <div className="card-b muted">No obligations match this filter{c.obligations === 0 ? ' yet. Run the analysis first.' : '.'}</div> : (
          <>
            <div className="tbox"><table className="t ob-t">
              <colgroup><col style={{ width: 96 }} /><col /><col style={{ width: 150 }} /><col style={{ width: 150 }} /><col style={{ width: 210 }} /><col style={{ width: 120 }} /><col style={{ width: 140 }} /><col style={{ width: 110 }} /></colgroup>
              <thead><tr><th>ID</th><th>Plain summary</th><th>Applies to</th><th>Deadline</th><th>Citation</th><th>Confidence</th><th>Status</th><th style={{ textAlign: 'right' }}>Details</th></tr></thead>
              <tbody>{pageRows.map((o) => (
                <tr key={o.id} className={open === o.id ? 'sel' : ''}>
                  <td><span className="id" style={{ fontWeight: 500 }}>{o.id}</span></td>
                  <td><div className="clamp2" title={o.plain_summary}>{o.plain_summary}</div>
                    <div className="ob-sub"><span className="small muted">{TYPE_LABEL[o.obligation_type]}</span>{o.review_status === 'pending_review' && <AiLabel />}</div></td>
                  <td className="small">{o.applies_to}</td>
                  <td className="due">{o.deadline ? <>{fmtDate(o.deadline)}{o.deadline_rel ? <div><span>{o.deadline_rel}</span></div> : null}</> : <span className="muted small">{o.deadline_text}</span>}</td>
                  <td className="cite-cell"><div className="cite-stack"><button type="button" className="cite" onClick={() => setOpen(o.id)} aria-label={`Open source ${o.cite.clause_ref} page ${o.cite.page}`}><FileText className="i i-sm" aria-hidden />{o.cite.clause_ref} · p.{o.cite.page}</button><div className="small muted cite-doc">{o.cite.doc}</div></div>{!o.cite.verified && <div style={{ marginTop: 4 }}><Verified ok={false} /></div>}</td>
                  <td><ConfChip conf={o.confidence} why={o.confidence_rationale} /></td>
                  <td><StatusChip status={o.review_status} /></td>
                  <td style={{ textAlign: 'right' }}><button className="btn btn-o btn-sm" onClick={() => setOpen(o.id)} aria-label={`View ${o.id} details and source`}><Eye className="i i-sm" aria-hidden />View</button></td>
                </tr>))}</tbody>
            </table></div>
            <Pager page={safePage} pageSize={PAGE_SIZE} total={rows.length} onPage={setPage} />
          </>
        )}
      </section>
      {open && <SourceDrawer id={open} onClose={() => setOpen(null)} />}
    </div>
  )
}
