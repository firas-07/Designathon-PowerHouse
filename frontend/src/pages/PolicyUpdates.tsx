import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'

import { api } from '../api/client'
import type { PolicyDraft } from '../api/types'
import { DecisionPanel } from '../components/DecisionPanel'
import { AiLabel, CiteChip, ConfChip, Empty, ErrorBox, Loading, PageHeader, Redline, StatusChip } from '../components/ui'

function Detail({ p }: { p: PolicyDraft }) {
  const [t, setT] = useState(p.proposed_text)
  return (
    <section className="b card">
      <div className="card-h"><div className="col" style={{ gap: 2 }}><span className="lbl">{p.id} · {p.policy_name}</span><h2 className="ct" style={{ fontSize: 18 }}>{p.policy_section_id} · {p.heading}</h2></div>
        <div className="row">{p.review_status === 'pending_review' ? <AiLabel text="AI draft — pending compliance officer review" /> : <StatusChip status={p.review_status} greenApproved />}<ConfChip conf={p.confidence} /></div></div>
      <div className="card-b col" style={{ gap: 16 }}>
        <div className="row small muted"><span><del>removed text</del></span><span><ins>added text</ins></span><span>· current version v{p.version} · owner {p.owner}</span></div>
        <div className="panel"><Redline before={p.current_text} after={p.review_status === 'pending_review' ? t : p.proposed_text} /></div>
        <span>{p.change_summary}</span>
        {p.cite && <div className="row"><span className="lbl">Based on</span><CiteChip cite={p.cite} /></div>}
        {p.review_status === 'pending_review' ? (
          <DecisionPanel key={p.id} entityType="policy_draft" entityId={p.id} edits={{ proposed_text: t }} hasChanges={t !== p.proposed_text}
            editFields={<div className="field"><label htmlFor="pt">Proposed wording</label><textarea id="pt" className="in" style={{ minHeight: 140 }} value={t} onChange={(e) => setT(e.target.value)} /></div>} />
        ) : p.review_comment ? <span className="small muted">Reviewer comment: {p.review_comment}</span> : null}
      </div>
    </section>
  )
}

export default function PolicyUpdates() {
  const q = useQuery({ queryKey: ['drafts'], queryFn: () => api.get<PolicyDraft[]>('/api/policy-drafts'), refetchInterval: 20000 })
  const [sel, setSel] = useState<string | null>(null)
  if (q.isPending) return <Loading />
  if (q.isError) return <ErrorBox error={q.error} retry={() => void q.refetch()} />
  if (q.data.length === 0) return <><PageHeader title="Policy Updates" /><Empty title="No drafted changes yet">Policy redlines appear here after a circular is analysed.</Empty></>
  const order = { pending_review: 0, edited: 1, approved: 2, rejected: 3 }
  const list = [...q.data].sort((a, b) => order[a.review_status] - order[b.review_status] || a.id.localeCompare(b.id))
  const cur = list.find((p) => p.id === sel) ?? list[0]
  return (
    <>
      <PageHeader title="Policy Updates" sub="AI-drafted changes to the policy handbook. Nothing is published until you approve it; approving publishes a new version." />
      <div className="split">
        <nav className="a card" aria-label="Drafted changes" style={{ flex: '1 1 280px', maxWidth: 340 }}>
          <div className="card-h"><h2 className="ct">Drafted changes</h2></div>
          <div style={{ maxHeight: '70vh', overflow: 'auto' }}>{list.map((p) => (
            <button key={p.id} className={`list-btn ${p.id === cur.id ? 'on' : ''}`} onClick={() => setSel(p.id)}>
              <div className="row" style={{ justifyContent: 'space-between' }}><span className="id">{p.policy_section_id}</span><StatusChip status={p.review_status} greenApproved /></div>
              <span style={{ fontWeight: 500 }}>{p.heading}</span><span className="small muted">{p.id} · from {p.gap_id}</span>
            </button>))}</div>
        </nav>
        <Detail key={cur.id} p={cur} />
      </div>
    </>
  )
}
