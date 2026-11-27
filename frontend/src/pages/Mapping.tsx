import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { Link, useParams } from 'react-router-dom'

import { api, pdfUrl } from '../api/client'
import type { Gap, Obligation } from '../api/types'
import { MappingGraph, type NodeRef } from '../components/MappingGraph'
import { AiLabel, CiteChip, ClauseText, ConfChip, CovChip, Drawer, Due, ErrorBox, Loading, PageHeader, SevChip, StatusChip, Verified } from '../components/ui'
import { ACTION_LABEL, fmtDate } from '../lib'

function Row({ k, children }: { k: string; children: React.ReactNode }) {
  return <div className="col" style={{ gap: 2 }}><span className="lbl">{k}</span><span style={{ lineHeight: 1.55 }}>{children}</span></div>
}

function NodeDetail({ n, o, gap }: { n: NodeRef; o: Obligation; gap: Gap | null | undefined }) {
  if (n.kind === 'clause') return (
    <div className="col" style={{ gap: 14 }}>
      <div className="row"><CiteChip cite={o.cite} /><Verified ok={o.cite.verified} /></div>
      <blockquote className="quote"><ClauseText text={o.clause_text ?? o.source_quote} quote={o.source_quote} /></blockquote>
      <a className="btn btn-g btn-sm" style={{ alignSelf: 'flex-start' }} href={pdfUrl(o.circular_id, o.cite.page)} target="_blank" rel="noreferrer">Open the PDF at page {o.cite.page}</a>
    </div>)
  if (n.kind === 'obl') return (
    <div className="col" style={{ gap: 14 }}>
      <div className="row"><StatusChip status={o.review_status} /><ConfChip conf={o.confidence} why={o.confidence_rationale} />{o.review_status === 'pending_review' && <AiLabel />}</div>
      <Row k="Plain summary">{o.plain_summary}</Row>
      <Row k="Must do">{o.action_required}</Row>
      <Row k="Who">{o.applies_to || '—'}</Row>
      <Row k="By when">{o.deadline ? fmtDate(o.deadline) : o.deadline_text}</Row>
      <Row k="Why this confidence">{o.confidence_rationale}</Row>
    </div>)
  if (n.kind === 'map') {
    const m = (o.mappings ?? []).find((x) => x.id === n.id)
    if (!m) return null
    return (
      <div className="col" style={{ gap: 14 }}>
        <div className="row"><span className="chip st-n">{m.target_type === 'none' ? 'Gap' : m.target_type === 'policy' ? 'Policy' : 'Control'}</span>{m.target_type !== 'none' && <span className="id">{m.target_id}</span>}<CovChip cov={m.coverage} outdated={m.outdated} /><ConfChip conf={m.confidence} /></div>
        <Row k="Name">{m.target_type === 'none' ? 'No matching policy or control' : m.name}</Row>
        {m.meta && <span className="small muted">{m.meta}</span>}
        {m.text && <blockquote className="quote" style={{ fontSize: 14 }}>“{m.text}”</blockquote>}
        <Row k="AI reason">{m.rationale}</Row>
      </div>)
  }
  if (n.kind === 'gap' && gap) return (
    <div className="col" style={{ gap: 14 }}>
      <div className="row"><span className={`chip ${gap.gap_type === 'missing' ? 'st-r' : 'st-p'}`}>{gap.gap_type[0].toUpperCase() + gap.gap_type.slice(1)}</span><SevChip sev={gap.severity} /><StatusChip status={gap.review_status} /></div>
      <Row k="Reason">{gap.reason}</Row>
      <Row k="Severity">{gap.severity_rationale}</Row>
      <Row k="Owner">{gap.owner || '—'}</Row>
      <Row k="Due"><Due date={fmtDate(gap.due_date)} rel={gap.due_rel} overdue={gap.overdue} /></Row>
      {gap.review_status === 'pending_review' ? <Link className="btn btn-p btn-sm" style={{ alignSelf: 'flex-start' }} to="/review">Review {gap.id}</Link> : <Link className="small" to="/gaps">Open Gaps &amp; Actions →</Link>}
    </div>)
  if (n.kind === 'act') {
    const a = (gap?.actions ?? []).find((x) => x.id === n.id)
    if (!a) return null
    return (
      <div className="col" style={{ gap: 14 }}>
        <div className="row"><span className="chip st-e">{ACTION_LABEL[a.status]}</span></div>
        <Row k="Task">{a.title}</Row>
        <Row k="What to do">{a.description}</Row>
        <Row k="Owner">{a.owner}</Row>
        <Row k="Due"><Due date={fmtDate(a.due_date)} rel={a.due_rel} overdue={a.overdue} /></Row>
        <Link className="small" to="/gaps?tab=actions">Open this in Gaps &amp; Actions →</Link>
      </div>)
  }
  if (n.kind === 'pol') {
    const d = (gap?.policy_drafts ?? []).find((x) => x.id === n.id)
    if (!d) return null
    return (
      <div className="col" style={{ gap: 14 }}>
        <div className="row"><span className="id">{d.policy_section_id}</span><StatusChip status={d.review_status} /></div>
        <Row k="Policy">{d.policy_name} · {d.heading}</Row>
        <Row k="What changes">{d.change_summary || '—'}</Row>
        <Row k="Proposed wording">{d.proposed_text}</Row>
        <Link className="small" to="/policy-updates">Open Policy Updates →</Link>
      </div>)
  }
  return null
}

export default function Mapping() {
  const { id = '' } = useParams()
  const [sel, setSel] = useState<NodeRef | null>(null)
  const q = useQuery({ queryKey: ['obligation', id], queryFn: () => api.get<Obligation>(`/api/obligations/${id}`) })
  const gapId = q.data?.gap?.id
  const gq = useQuery({ queryKey: ['gap', gapId], enabled: !!gapId, queryFn: () => api.get<Gap>(`/api/gaps/${gapId}`) })
  if (q.isPending) return <Loading />
  if (q.isError) return <ErrorBox error={q.error} />
  const o = q.data
  const gap = gq.data ?? o.gap
  const titles: Record<NodeRef['kind'], string> = { clause: 'What the regulator says', obl: `Obligation ${o.id}`, map: 'Match in our documents', gap: `Gap ${gap?.id ?? ''}`, act: 'Action', pol: 'Policy change' }
  return (
    <>
      <PageHeader title={`${o.id} · ${o.plain_summary.slice(0, 80)}${o.plain_summary.length > 80 ? '…' : ''}`} sub={<Link to={`/circulars/${o.circular_id}`}>← {o.circular}</Link>}>
        <a className="btn btn-g" href={pdfUrl(o.circular_id, o.cite.page)} target="_blank" rel="noreferrer">View in PDF</a>
      </PageHeader>
      <MappingGraph o={o} gap={gap} selected={sel ? `${sel.kind}:${sel.id}` : null} onOpen={setSel} />
      {sel && (
        <Drawer title={titles[sel.kind]} sub="Details" onClose={() => setSel(null)}>
          <div className="dr-body" style={{ padding: '20px 24px' }}><NodeDetail n={sel} o={o} gap={gap} /></div>
        </Drawer>
      )}
    </>
  )
}
