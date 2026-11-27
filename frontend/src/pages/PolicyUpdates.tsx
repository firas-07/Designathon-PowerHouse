import { useQuery } from '@tanstack/react-query'
import { BookOpen, FileText, History, User } from 'lucide-react'
import { useMemo, useState } from 'react'
import { Link } from 'react-router-dom'

import { api } from '../api/client'
import type { PolicyDraft } from '../api/types'
import { DecisionPanel } from '../components/DecisionPanel'
import { AiLabel, CiteChip, ConfChip, Empty, ErrorBox, Loading, PageHeader, Redline, StatusChip } from '../components/ui'

type Filter = 'all' | 'pending_review' | 'approved' | 'rejected'
const FILTERS: [Filter, string][] = [['all', 'All'], ['pending_review', 'Pending'], ['approved', 'Approved'], ['rejected', 'Rejected']]
const polId = (sectionId: string) => sectionId.split('§')[0]

function Detail({ p }: { p: PolicyDraft }) {
  const [t, setT] = useState(p.proposed_text)
  const [view, setView] = useState<'redline' | 'side'>('redline')
  const pending = p.review_status === 'pending_review'
  const after = pending ? t : p.proposed_text
  return (
    <section className="b card pu-detail">
      <div className="pu-head">
        <div className="col" style={{ gap: 4, minWidth: 0 }}>
          <span className="small muted">{p.policy_name} · {polId(p.policy_section_id)}</span>
          <h2 className="pu-title">{p.policy_section_id} · {p.heading}</h2>
        </div>
        <div className="row" style={{ flexWrap: 'nowrap' }}>
          {pending ? <AiLabel text="AI draft — pending compliance officer review" /> : <StatusChip status={p.review_status} greenApproved />}
          <ConfChip conf={p.confidence} />
        </div>
      </div>

      <div className="pu-meta">
        <span><FileText className="i i-sm" aria-hidden />{p.id}</span>
        <span><History className="i i-sm" aria-hidden />Version {p.version}</span>
        <span><User className="i i-sm" aria-hidden />Owner {p.owner || '—'}</span>
        <span><BookOpen className="i i-sm" aria-hidden />From {p.gap_id}</span>
      </div>

      {p.change_summary && <div className="pu-why"><span className="lbl">What changes</span><p>{p.change_summary}</p></div>}

      <div className="pu-body">
        <div className="row" style={{ justifyContent: 'space-between' }}>
          <h3 className="pu-sec">Policy wording</h3>
          <div className="seg" role="group" aria-label="View">
            <button className={view === 'redline' ? 'on txt' : 'txt'} onClick={() => setView('redline')}>Changes</button>
            <button className={view === 'side' ? 'on txt' : 'txt'} onClick={() => setView('side')}>Before / after</button>
          </div>
        </div>
        {view === 'redline' ? (
          <>
            <div className="row small muted"><span><del>removed text</del></span><span><ins>added text</ins></span></div>
            <div className="panel"><Redline before={p.current_text} after={after} /></div>
          </>
        ) : (
          <div className="pu-side">
            <div className="pu-col"><span className="lbl">Before</span><p>{p.current_text}</p></div>
            <div className="pu-col after"><span className="lbl">After</span><p>{after}</p></div>
          </div>
        )}
      </div>

      {p.cite && <div className="pu-foot"><span className="lbl">Based on</span><CiteChip cite={p.cite} /></div>}

      {pending ? (
        <div className="pu-decide">
          <DecisionPanel key={p.id} entityType="policy_draft" entityId={p.id} edits={{ proposed_text: t }} hasChanges={t !== p.proposed_text}
            editFields={<div className="field"><label htmlFor="pt">Proposed wording</label><textarea id="pt" className="in" style={{ minHeight: 140 }} value={t} onChange={(e) => setT(e.target.value)} /></div>} />
        </div>
      ) : p.review_comment ? <div className="pu-foot"><span className="small muted">Reviewer comment: {p.review_comment}</span></div> : null}
    </section>
  )
}

export default function PolicyUpdates() {
  const q = useQuery({ queryKey: ['drafts'], queryFn: () => api.get<PolicyDraft[]>('/api/policy-drafts'), refetchInterval: 20000 })
  const [sel, setSel] = useState<string | null>(null)
  const [f, setF] = useState<Filter>('all')
  const [term, setTerm] = useState('')
  const data = q.data
  const groups = useMemo(() => {
    const order = { pending_review: 0, edited: 1, approved: 2, rejected: 3 }
    const t = term.trim().toLowerCase()
    const rows = [...(data ?? [])]
      .filter((p) => (f === 'all' || p.review_status === f || (f === 'approved' && p.review_status === 'edited')) && (!t || `${p.heading} ${p.policy_section_id} ${p.policy_name} ${p.id}`.toLowerCase().includes(t)))
      .sort((a, b) => a.policy_section_id.localeCompare(b.policy_section_id) || order[a.review_status] - order[b.review_status] || a.id.localeCompare(b.id))
    const m = new Map<string, PolicyDraft[]>()
    rows.forEach((p) => m.set(polId(p.policy_section_id), [...(m.get(polId(p.policy_section_id)) ?? []), p]))
    return Array.from(m.entries())
  }, [data, f, term])
  if (q.isPending) return <Loading />
  if (q.isError) return <ErrorBox error={q.error} retry={() => void q.refetch()} />
  if (q.data.length === 0) return <><PageHeader title="Policy Updates" /><Empty title="No drafted changes yet">Policy redlines appear here after a circular is analysed.</Empty></>
  const all = q.data
  const count = (s: string) => all.filter((p) => p.review_status === s || (s === 'approved' && p.review_status === 'edited')).length
  const flat = groups.flatMap(([, ps]) => ps)
  const cur = flat.find((p) => p.id === sel) ?? flat[0]
  const policies = new Set(all.map((p) => polId(p.policy_section_id))).size
  const stats = [['Drafted changes', all.length, 'from approved gaps'], ['Pending review', count('pending_review'), 'waiting for you'], ['Approved', count('approved'), 'published to the handbook'], ['Policies affected', policies, 'in the handbook']] as const
  return (
    <>
      <PageHeader title="Policy Updates" sub="AI-drafted changes to the policy handbook. Nothing is published until you approve it; approving publishes a new version." />
      <section className="kpis" aria-label="Summary">
        {stats.map(([l, v, s]) => <div key={l} className="card kpi"><span className="lbl">{l}</span><span className="n">{v}</span><span className="small muted">{s}</span></div>)}
      </section>
      <div className="split">
        <nav className="a card pu-list" aria-label="Drafted changes" style={{ flex: '1 1 300px', maxWidth: 360 }}>
          <div className="pu-list-h">
            <div className="row" style={{ gap: 6 }}>{FILTERS.map(([k, l]) => (
              <button key={k} className={`btn btn-sm ${f === k ? 'btn-p' : 'btn-g'}`} onClick={() => setF(k)}>{l} {k === 'all' ? all.length : count(k)}</button>))}</div>
            <input className="in" placeholder="Search policy or section" aria-label="Search" value={term} onChange={(e) => setTerm(e.target.value)} />
          </div>
          <div className="pu-scroll">
            {flat.length === 0 && <div className="card-b muted small">No changes match.</div>}
            {groups.map(([pid, ps]) => (
              <div key={pid}>
                <div className="pu-grp"><span className="id">{pid}</span><span>{ps[0].policy_name}</span><span className="muted small">{ps.length}</span></div>
                {ps.map((p) => (
                  <button key={p.id} className={`list-btn ${cur && p.id === cur.id ? 'on' : ''}`} onClick={() => setSel(p.id)}>
                    <div className="row" style={{ justifyContent: 'space-between', flexWrap: 'nowrap' }}><span className="id">{p.policy_section_id}</span><StatusChip status={p.review_status} greenApproved /></div>
                    <span style={{ fontWeight: 500 }}>{p.heading}</span><span className="small muted">{p.id} · from {p.gap_id}</span>
                  </button>))}
              </div>))}
          </div>
        </nav>
        {cur ? <Detail key={cur.id} p={cur} /> : <section className="card card-b muted b">Pick a change on the left.</section>}
      </div>
      <Link className="small muted" to="/policies">Open the Policy Handbook to read the published policies →</Link>
    </>
  )
}
