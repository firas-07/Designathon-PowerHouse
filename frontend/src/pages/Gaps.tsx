import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { Eye } from 'lucide-react'
import { Link, useSearchParams } from 'react-router-dom'

import { api } from '../api/client'
import type { Action, CircularRow, Gap, Sev } from '../api/types'
import { useToast } from '../toast'
import { AiLabel, CiteChip, ConfChip, Drawer, Due, ErrorBox, Loading, PageHeader, Pager, SevChip, StatusChip, Spin } from '../components/ui'
import { ReassignBulk, ReassignOne, VerifyAll } from '../components/Reassign'
import { ACTION_LABEL, fmtDate, fmtSize, SEV_LABEL } from '../lib'

const PAGE_SIZE = 10
const FLOW = ['issued', 'in_progress', 'evidence_submitted', 'closed']

function ActionPanel({ a }: { a: Action }) {
  const qc = useQueryClient()
  const toast = useToast()
  const [note, setNote] = useState('')
  const done = (msg: string) => { toast(msg); void qc.invalidateQueries() }
  const verify = useMutation({ mutationFn: () => api.post(`/api/actions/${a.id}/verify`, { comment: note }), onSuccess: () => done(`${a.id} verified and closed.`), onError: (e) => toast((e as Error).message, 'error') })
  const back = useMutation({ mutationFn: () => api.post(`/api/actions/${a.id}/send-back`, { comment: note }), onSuccess: () => done(`${a.id} sent back to ${a.owner}.`), onError: (e) => toast((e as Error).message, 'error') })
  const idx = FLOW.indexOf(a.status)
  return (
    <div className="card card-b col" style={{ gap: 12 }}>
      <div className="dr-h act">The action <span>the task that closes the gap</span></div>
      <div className="row" style={{ justifyContent: 'space-between' }}><div className="row"><span className="id">{a.id}</span><strong style={{ fontWeight: 500 }}>{a.title}</strong></div>
        <span className={`chip ${a.status === 'closed' ? 'st-a' : a.status === 'cancelled' ? 'st-r' : a.status === 'draft' ? 'st-p' : 'st-e'}`}>{ACTION_LABEL[a.status]}</span></div>
      {a.status === 'draft' && <AiLabel text="Draft — not issued until the gap is approved" />}
      <span>{a.description}</span>
      <div className="row small muted"><span>Owner: {a.owner}</span><span>·</span><Due date={fmtDate(a.due_date)} rel={a.due_rel} overdue={a.overdue} /></div>
      {a.status !== 'draft' && a.status !== 'cancelled' && (
        <div className="tl">{['Issued', 'In progress', 'Evidence submitted', 'Closed'].map((l, i) => (
          <div className="s" key={l}><span className={`dot ${i <= idx ? 'dn' : i === idx + 1 ? 'nw' : ''}`} style={{ width: 18, height: 18 }} /><span style={{ fontWeight: i === idx ? 500 : 400 }}>{l}</span></div>))}</div>
      )}
      <div className="col" style={{ gap: 6 }}><span className="lbl">Evidence · uploaded by the owner from My Tasks</span>
        {a.evidence.length === 0 ? <span className="muted small">No evidence yet.</span> : a.evidence.map((e) => (
          <div className="row" key={e.id} style={{ justifyContent: 'space-between' }}><a href={`/api/evidence/${e.id}/download`}>{e.filename}</a><span className="small muted">{fmtSize(e.size)} · {e.uploaded_by}</span></div>))}
      </div>
      <ReassignOne a={a} />
      {a.owner_note && <span className="small muted">Owner note: {a.owner_note}</span>}
      {a.status === 'evidence_submitted' && (
        <div className="col" style={{ gap: 8 }}>
          <textarea className="in" placeholder="Comment (required to send back)" value={note} onChange={(e) => setNote(e.target.value)} aria-label="Comment" />
          <div className="row" style={{ justifyContent: 'flex-end' }}><button className="btn btn-g" disabled={!note.trim() || back.isPending} onClick={() => back.mutate()}>{back.isPending && <Spin />}Send back</button><button className="btn btn-p" disabled={verify.isPending} onClick={() => verify.mutate()}>{verify.isPending && <Spin />}Mark verified</button></div>
        </div>
      )}
      {a.status === 'closed' && <span className="small muted">Verified by {a.verified_by}.</span>}
    </div>
  )
}

function GapsTab({ cir }: { cir: string }) {
  const [sev, setSev] = useState<Sev | 'all'>('all')
  const [page, setPage] = useState(1)
  const [open, setOpen] = useState<string | null>(null)
  const q = useQuery({ queryKey: ['gaps'], queryFn: () => api.get<Gap[]>('/api/gaps'), refetchInterval: 15000 })
  const detail = useQuery({ queryKey: ['gap', open], enabled: !!open, queryFn: () => api.get<Gap>(`/api/gaps/${open}`) })
  if (q.isPending) return <Loading />
  if (q.isError) return <ErrorBox error={q.error} retry={() => void q.refetch()} />
  const all = q.data.filter((g) => !cir || g.circular_id === cir)
  const rows = all.filter((g) => sev === 'all' || g.severity === sev)
  const safePage = Math.min(page, Math.max(1, Math.ceil(rows.length / PAGE_SIZE)))
  const pageRows = rows.slice((safePage - 1) * PAGE_SIZE, safePage * PAGE_SIZE)
  const d = detail.data
  return (
    <>
      <div className="row">{(['all', 'critical', 'high', 'medium', 'low'] as const).map((s) => (
        <button key={s} className={`btn btn-sm ${sev === s ? 'btn-p' : 'btn-g'}`} onClick={() => { setSev(s); setPage(1) }}>{s === 'all' ? `All (${all.length})` : `${SEV_LABEL[s]} (${all.filter((g) => g.severity === s).length})`}</button>))}</div>
      <>
        <section className="card">
          {rows.length === 0 ? <div className="card-b muted">No gaps here. Analyse a circular first.</div> : (
            <><div className="tbox"><table className="t">
              <thead><tr><th>Gap</th><th>Obligation</th><th>Policy / control</th><th>Type</th><th>Severity</th><th>Owner</th><th>Due</th><th>Status</th><th style={{ textAlign: 'right' }}>Details</th></tr></thead>
              <tbody>{pageRows.map((g) => (
                <tr key={g.id} className={open === g.id ? 'sel' : ''} onClick={() => setOpen(g.id)} style={{ cursor: 'pointer' }}>
                  <td><span className="id">{g.id}</span></td>
                  <td style={{ minWidth: 220 }}>{g.obligation_summary}<div style={{ marginTop: 4 }}>{g.cite && <CiteChip cite={g.cite} />}</div></td>
                  <td className="small">{g.policy_ref}</td>
                  <td><span className={`chip ${g.gap_type === 'missing' ? 'st-r' : 'st-p'}`}>{g.gap_type}</span></td>
                  <td><SevChip sev={g.severity} /></td><td className="small">{g.owner}</td>
                  <td><Due date={fmtDate(g.due_date)} rel={g.due_rel} overdue={g.overdue} /></td>
                  <td><span className="chip st-n">{g.status}</span></td>
                  <td style={{ textAlign: 'right' }}><button className="btn btn-o btn-sm" onClick={(e) => { e.stopPropagation(); setOpen(g.id) }} aria-label={`View ${g.id}`}><Eye className="i i-sm" aria-hidden />View</button></td>
                </tr>))}</tbody>
            </table></div>
              <Pager page={safePage} pageSize={PAGE_SIZE} total={rows.length} onPage={setPage} /></>
          )}
        </section>
        {open && (
          <Drawer title={open} sub="Gap" onClose={() => setOpen(null)}>
            <div className="col dr-body">
              {detail.isPending ? <Loading /> : d && (<>
                <div className="card card-b col" style={{ gap: 10 }}>
                  <div className="dr-h gap">The gap <span>what the regulation requires and we lack</span></div>
                  <div className="row" style={{ justifyContent: 'space-between' }}><span className="id">{d.id}</span><div className="row"><SevChip sev={d.severity} /><StatusChip status={d.review_status} /><ConfChip conf={d.confidence} /></div></div>
                  <span>{d.reason}</span><span className="small muted">{d.severity_rationale}</span>
                  {d.review_status === 'pending_review' ? <div className="row"><AiLabel /><Link className="small" to="/review">Review in queue →</Link></div> : d.review_comment && <span className="small muted">Reviewer comment: {d.review_comment}</span>}
                  <Link className="small" to={`/obligations/${d.obligation_id}`}>See mapping →</Link>
                </div>
                {(d.actions ?? []).map((a) => <ActionPanel key={a.id} a={a} />)}
                {(d.policy_drafts ?? []).length > 0 && <div className="card card-b small"><div className="dr-h pol">Policy change <span>proposed wording for the handbook</span></div>Policy changes drafted: {(d.policy_drafts ?? []).map((p) => `${p.policy_section_id} (${p.review_status.replace('_', ' ')})`).join(', ')} · <Link to="/policy-updates">open Policy Updates</Link></div>}
              </>)}
            </div>
          </Drawer>
        )}
      </>
    </>
  )
}

const ACT_FILTERS: { key: string; label: string; match: (a: Action) => boolean }[] = [
  { key: 'all', label: 'All', match: () => true },
  { key: 'draft', label: 'Awaiting gap approval', match: (a) => a.status === 'draft' },
  { key: 'open', label: 'With owners', match: (a) => a.status === 'issued' || a.status === 'in_progress' },
  { key: 'verify', label: 'Evidence to verify', match: (a) => a.status === 'evidence_submitted' },
  { key: 'closed', label: 'Closed', match: (a) => a.status === 'closed' },
]

function ActionsTab({ cir }: { cir: string }) {
  const [f, setF] = useState('all')
  const [page, setPage] = useState(1)
  const [open, setOpen] = useState<string | null>(null)
  const q = useQuery({ queryKey: ['actions'], queryFn: () => api.get<Action[]>('/api/actions'), refetchInterval: 15000 })
  if (q.isPending) return <Loading />
  if (q.isError) return <ErrorBox error={q.error} retry={() => void q.refetch()} />
  const cur = ACT_FILTERS.find((x) => x.key === f) ?? ACT_FILTERS[0]
  const base = q.data.filter((a) => a.status !== 'cancelled' && (!cir || a.circular_id === cir))
  const rows = base.filter((a) => cur.match(a))
  const safePage = Math.min(page, Math.max(1, Math.ceil(rows.length / PAGE_SIZE)))
  const pageRows = rows.slice((safePage - 1) * PAGE_SIZE, safePage * PAGE_SIZE)
  const sel = q.data.find((a) => a.id === open)
  return (
    <>
      <div className="row" style={{ justifyContent: 'space-between' }}><div className="row">{ACT_FILTERS.map((x) => (
        <button key={x.key} className={`btn btn-sm ${f === x.key ? 'btn-p' : 'btn-g'}`} onClick={() => { setF(x.key); setPage(1) }}>{x.label} ({base.filter((a) => x.match(a)).length})</button>))}</div><div className="row"><VerifyAll count={q.data.filter((a) => a.status === 'evidence_submitted').length} /><ReassignBulk actions={q.data} /></div></div>
      <>
        <section className="card">
          {rows.length === 0 ? <div className="card-b muted">No actions here yet. Approve a gap in the Review Queue to issue its action to the owner.</div> : (
            <><div className="tbox"><table className="t">
              <thead><tr><th>Action</th><th>What to do</th><th>Owner</th><th>Severity</th><th>Due</th><th>Status</th><th style={{ textAlign: 'right' }}>Details</th></tr></thead>
              <tbody>{pageRows.map((a) => (
                <tr key={a.id} className={open === a.id ? 'sel' : ''} onClick={() => setOpen(a.id)} style={{ cursor: 'pointer' }}>
                  <td><span className="id">{a.id}</span><div className="small muted">{a.gap_id}</div></td>
                  <td style={{ minWidth: 240 }}>{a.title}<div style={{ marginTop: 4 }}>{a.cite && <CiteChip cite={a.cite} />}</div></td>
                  <td className="small">{a.owner}</td>
                  <td>{a.severity ? <SevChip sev={a.severity} /> : '—'}</td>
                  <td><Due date={fmtDate(a.due_date)} rel={a.due_rel} overdue={a.overdue} /></td>
                  <td><span className={`chip ${a.status === 'closed' ? 'st-a' : a.status === 'draft' ? 'st-p' : 'st-e'}`}>{ACTION_LABEL[a.status]}</span></td>
                  <td style={{ textAlign: 'right' }}><button className="btn btn-o btn-sm" onClick={(e) => { e.stopPropagation(); setOpen(a.id) }} aria-label={`View ${a.id}`}><Eye className="i i-sm" aria-hidden />View</button></td>
                </tr>))}</tbody>
            </table></div>
            <Pager page={safePage} pageSize={PAGE_SIZE} total={rows.length} onPage={setPage} /></>
          )}
        </section>
        {sel && <Drawer title={sel.id} sub="Action" onClose={() => setOpen(null)}><div className="col dr-body"><ActionPanel a={sel} /><Link className="small" to="/gaps?tab=gaps">See the gap {sel.gap_id} →</Link></div></Drawer>}
      </>
    </>
  )
}

export default function Gaps() {
  const [sp, setSp] = useSearchParams()
  const tab = sp.get('tab') === 'actions' ? 'actions' : 'gaps'
  const gaps = useQuery({ queryKey: ['gaps'], queryFn: () => api.get<Gap[]>('/api/gaps'), refetchInterval: 15000 })
  const acts = useQuery({ queryKey: ['actions'], queryFn: () => api.get<Action[]>('/api/actions'), refetchInterval: 15000 })
  const circs = useQuery({ queryKey: ['circulars'], queryFn: () => api.get<CircularRow[]>('/api/circulars') })
  const cir = sp.get('circular') ?? ''
  const nG = (gaps.data ?? []).filter((g) => !cir || g.circular_id === cir).length
  const nA = (acts.data ?? []).filter((a) => a.status !== 'cancelled' && (!cir || a.circular_id === cir)).length
  const setParam = (next: { tab?: string; circular?: string }) => {
    const t = next.tab ?? tab
    const c = next.circular ?? cir
    const o: Record<string, string> = {}
    if (t === 'actions') o.tab = 'actions'
    if (c) o.circular = c
    setSp(o)
  }
  return (
    <>
      <PageHeader title="Gaps & Actions" sub="Gaps are what the regulation requires and we lack. Actions are the tasks that close them, and they reach owners only after you approve the gap." />
      <div className="row" role="tablist" aria-label="Gaps or actions" style={{ borderBottom: '1px solid #CBD0E5', gap: 4 }}>
        {([['gaps', `Gaps (${gaps.data ? nG : '…'})`], ['actions', `Actions (${acts.data ? nA : '…'})`]] as const).map(([k, l]) => (
          <button key={k} role="tab" aria-selected={tab === k} className={`btn ${tab === k ? 'btn-p' : 'btn-g'}`} style={{ borderBottomLeftRadius: 0, borderBottomRightRadius: 0 }} onClick={() => setParam({ tab: k })}>{l}</button>))}
      </div>
      <div className="row" style={{ gap: 8 }}>
        <label htmlFor="cirsel" className="small muted">Circular (PDF)</label>
        <select id="cirsel" className="in" style={{ width: 'auto', maxWidth: 520, height: 36 }} value={cir} onChange={(e) => setParam({ circular: e.target.value })}>
          <option value="">All circulars</option>
          {(circs.data ?? []).map((c) => <option key={c.id} value={c.id}>{c.regulator} · {c.short_name}</option>)}
        </select>
      </div>
      {tab === 'gaps' ? <GapsTab key={cir} cir={cir} /> : <ActionsTab key={cir} cir={cir} />}
    </>
  )
}
