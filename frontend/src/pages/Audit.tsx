import { useQuery } from '@tanstack/react-query'
import { Bot, ChevronDown, ChevronRight, ShieldCheck, User as UserIcon } from 'lucide-react'
import { useState } from 'react'

import { api } from '../api/client'
import type { AuditRow, CircularRow } from '../api/types'
import { ErrorBox, Loading, PageHeader } from '../components/ui'
import { auditCsv, downloadText, fmtTs } from '../lib'

const ACTION: Record<string, string> = {
  uploaded_circular: 'uploaded circular', extracted_obligations: 'extracted obligations', mapped_obligations: 'mapped obligations to policies', flagged_gaps: 'flagged gaps',
  drafted_actions: 'drafted actions and policy redlines', checked_applicability: 'checked applicability', wrote_summary: 'wrote plain-language summary', pipeline_complete: 'finished analysis',
  review_approve: 'approved', review_edit: 'edited and approved', review_reject: 'rejected', issued_action: 'issued action to owner', published_policy: 'published policy',
  uploaded_evidence: 'uploaded evidence', submitted_evidence: 'submitted evidence', verified_and_closed: 'verified and closed', sent_back: 'sent back', asked_policy_question: 'asked Ask Hexa Guard',
}

export default function Audit() {
  const [actor, setActor] = useState('all')
  const [circ, setCirc] = useState('all')
  const [days, setDays] = useState('0')
  const [open, setOpen] = useState<Set<number>>(new Set())
  const circs = useQuery({ queryKey: ['circulars'], queryFn: () => api.get<CircularRow[]>('/api/circulars') })
  const params = new URLSearchParams({ limit: '500' })
  if (actor !== 'all') params.set('actor_type', actor)
  if (circ !== 'all') params.set('circular', circ)
  if (days !== '0') params.set('days', days)
  const q = useQuery({ queryKey: ['audit', actor, circ, days], queryFn: () => api.get<{ count: number; events: AuditRow[] }>(`/api/audit?${params}`), refetchInterval: 10000 })
  const chain = useQuery({ queryKey: ['audit-verify', q.data?.count], queryFn: () => api.get<{ ok: boolean; checked: number; first_broken_id: number | null }>('/api/audit/verify') })
  const toggle = (id: number) => setOpen((s) => { const n = new Set(s); if (n.has(id)) n.delete(id); else n.add(id); return n })
  return (
    <>
      <PageHeader title="Audit Trail" sub="Every AI step and every human decision, in order. Entries are hash-chained and cannot be edited.">
        <span className={`chip ${chain.data?.ok === false ? 'st-r' : 'st-a'}`}><ShieldCheck className="i i-sm" aria-hidden />{chain.data ? (chain.data.ok ? `Chain integrity: verified (${chain.data.checked})` : `Chain BROKEN at #${chain.data.first_broken_id}`) : 'Verifying…'}</span>
        <button className="btn btn-g" disabled={!q.data} onClick={() => q.data && downloadText('audit-trail.csv', auditCsv(q.data.events))}>Export CSV</button>
      </PageHeader>
      <div className="row">
        <select className="in" style={{ width: 'auto' }} aria-label="Actor" value={actor} onChange={(e) => setActor(e.target.value)}><option value="all">All actors</option><option value="person">People</option><option value="agent">AI agents</option></select>
        <select className="in" style={{ width: 'auto' }} aria-label="Circular" value={circ} onChange={(e) => setCirc(e.target.value)}><option value="all">All circulars</option>{circs.data?.map((c) => <option key={c.id} value={c.id}>{c.short_name}</option>)}</select>
        <select className="in" style={{ width: 'auto' }} aria-label="Date" value={days} onChange={(e) => setDays(e.target.value)}><option value="0">All time</option><option value="1">Today</option><option value="7">Last 7 days</option><option value="30">Last 30 days</option></select>
        <span className="small muted">{q.data?.count ?? 0} entries</span>
      </div>
      {q.isPending ? <Loading /> : q.isError ? <ErrorBox error={q.error} /> : (
        <section className="card">
          {q.data.events.length === 0 && <div className="card-b muted">No entries match.</div>}
          {q.data.events.map((r) => {
            const isOpen = open.has(r.id)
            const keys = Array.from(new Set([...Object.keys(r.before), ...Object.keys(r.after)]))
            return (
              <div key={r.id} style={{ borderBottom: '1px solid #CBD0E5', padding: '12px 20px' }}>
                <div className="row" style={{ justifyContent: 'space-between', alignItems: 'flex-start' }}>
                  <div className="row" style={{ gap: 10, alignItems: 'flex-start', flex: '1 1 420px', minWidth: 0 }}>
                    {r.actor_type === 'person' ? <UserIcon className="i" style={{ color: '#3C2CDA' }} aria-label="Person" /> : <Bot className="i" style={{ color: '#535983' }} aria-label="AI agent" />}
                    <div className="col" style={{ gap: 2 }}>
                      <span><b style={{ fontWeight: 500 }}>{r.actor_name}</b> {ACTION[r.action] ?? r.action.replace(/_/g, ' ')} {r.entity_id && <span className="id">{r.entity_id}</span>}</span>
                      <span className="small muted">{r.circular_id && `${r.circular_id} · `}hash {r.hash.slice(0, 8)}…{r.model ? ` · ${r.model}` : ''}{r.prompt_version ? ` · ${r.prompt_version}` : ''}</span>
                      {r.comment && <span className="small">Comment · “{r.comment}”</span>}
                    </div>
                  </div>
                  <div className="row"><span className="small muted" style={{ fontVariantNumeric: 'tabular-nums' }}>{fmtTs(r.ts)}</span>
                    <button className="btn btn-g btn-sm" aria-expanded={isOpen} onClick={() => toggle(r.id)}>{isOpen ? <ChevronDown className="i" aria-hidden /> : <ChevronRight className="i" aria-hidden />}Details</button></div>
                </div>
                {isOpen && (
                  <div className="diff" style={{ marginTop: 10 }}>
                    {keys.length === 0 ? <div>No field changes recorded.</div> : keys.map((k) => (
                      <div key={k} className="col" style={{ gap: 6 }}><span className="lbl">{k}</span>
                        <span className="bef" style={{ padding: 6, borderRadius: 4 }}>before · {JSON.stringify(r.before[k] ?? '—')}</span><span className="aft" style={{ padding: 6, borderRadius: 4 }}>after · {JSON.stringify(r.after[k] ?? '—')}</span></div>))}
                    {Object.keys(r.extra).length > 0 && <div style={{ gridColumn: '1 / -1' }} className="small muted">{JSON.stringify(r.extra).slice(0, 400)}</div>}
                  </div>
                )}
              </div>
            )
          })}
        </section>
      )}
    </>
  )
}
