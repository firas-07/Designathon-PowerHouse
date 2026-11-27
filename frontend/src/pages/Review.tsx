import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { Link } from 'react-router-dom'

import { api, pdfUrl } from '../api/client'
import type { Gap, Obligation, PolicyDraft, QueueItem, Sev } from '../api/types'
import { useAssignees } from '../components/useAssignees'
import { ApproveAll } from '../components/ApproveAll'
import { DecisionPanel } from '../components/DecisionPanel'
import { AiLabel, CiteChip, ConfChip, Due, Empty, ErrorBox, Loading, PageHeader, Redline, SevChip, Verified, ClauseText } from '../components/ui'
import { fmtDate, TYPE_LABEL } from '../lib'

const KIND: Record<QueueItem['kind'], string> = { obligation: 'Obligation', gap: 'Gap', policy_draft: 'Policy change' }

const Field = ({ label, children, id }: { label: string; children: React.ReactNode; id: string }) => <div className="field"><label htmlFor={id}>{label}</label>{children}</div>

function ObligationCard({ o }: { o: Obligation }) {
  const init: Record<string, string> = { plain_summary: o.plain_summary, action_required: o.action_required, applies_to: o.applies_to, deadline_text: o.deadline_text, deadline: o.deadline ?? '', source_quote: o.source_quote }
  const [e, setE] = useState(init)
  const changed = Object.fromEntries(Object.entries(e).filter(([k, v]) => v !== init[k]))
  const set = (k: string) => (ev: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement>) => setE({ ...e, [k]: ev.target.value })
  return (
    <>
      <div className="row small"><span className="chip st-n">{TYPE_LABEL[o.obligation_type]}</span><span className="muted">Applies to: {o.applies_to || '—'}</span><span className="muted">· Timing: {o.deadline_text}</span></div>
      <div className="panel col" style={{ gap: 6 }}><span className="lbl">Plain-language summary</span><span>{o.plain_summary}</span><span className="small muted"><b style={{ fontWeight: 500 }}>Must do:</b> {o.action_required}</span></div>
      <Link className="small" to={`/obligations/${o.id}`}>See how it maps to our policies →</Link>
      <DecisionPanel key={o.id} entityType="obligation" entityId={o.id} edits={changed} hasChanges={Object.keys(changed).length > 0}
        editFields={<>
          <Field id="e1" label="Plain summary"><textarea id="e1" className="in" value={e.plain_summary} onChange={set('plain_summary')} /></Field>
          <Field id="e2" label="Action required"><textarea id="e2" className="in" value={e.action_required} onChange={set('action_required')} /></Field>
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit,minmax(200px,1fr))', gap: 12 }}>
            <Field id="e3" label="Applies to"><input id="e3" className="in" value={e.applies_to} onChange={set('applies_to')} /></Field>
            <Field id="e4" label="Timing (as stated)"><input id="e4" className="in" value={e.deadline_text} onChange={set('deadline_text')} /></Field>
            <Field id="e5" label="Deadline date"><input id="e5" type="date" className="in" value={e.deadline} onChange={set('deadline')} /></Field>
          </div>
          <Field id="e6" label="Source quote (must match the clause text exactly)"><textarea id="e6" className="in" value={e.source_quote} onChange={set('source_quote')} /></Field>
        </>} />
    </>
  )
}

function GapCard({ g }: { g: Gap }) {
  const people = useAssignees()
  const init: Record<string, string> = { owner_email: g.owner_email, severity: g.severity, due_date: g.due_date ?? '', reason: g.reason }
  const [e, setE] = useState(init)
  const changed = Object.fromEntries(Object.entries(e).filter(([k, v]) => v !== init[k]))
  const set = (k: string) => (ev: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement | HTMLSelectElement>) => setE({ ...e, [k]: ev.target.value })
  const owners = people.data ?? []
  const act = g.actions?.[0]
  const dueEff = e.due_date !== (g.due_date ?? '') ? e.due_date : g.due_date
  return (
    <>
      <div className="row"><span className={`chip ${g.gap_type === 'missing' ? 'st-r' : 'st-p'}`}>{g.gap_type[0].toUpperCase() + g.gap_type.slice(1)}</span><SevChip sev={g.severity} /><Due date={fmtDate(dueEff)} rel={g.due_rel} overdue={g.overdue} /></div>
      <dl className="col" style={{ gap: 6, margin: 0 }}>
        {[['Owner', g.owner], ['Mapped to', g.policy_ref], ['Draft action', act ? `${act.id} · ${act.title}` : '—']].map(([k, v]) => <div className="row" key={k} style={{ alignItems: 'flex-start' }}><dt className="lbl" style={{ width: 90 }}>{k}</dt><dd style={{ margin: 0, flex: 1 }}>{v}</dd></div>)}
      </dl>
      <div className="panel col" style={{ gap: 6 }}><span><b style={{ fontWeight: 500 }}>Reason ·</b> {g.reason}</span><span className="small muted"><b style={{ fontWeight: 500 }}>Severity ·</b> {g.severity_rationale}</span></div>
      <DecisionPanel key={g.id} entityType="gap" entityId={g.id} edits={changed} hasChanges={Object.keys(changed).length > 0}
        editFields={<div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit,minmax(200px,1fr))', gap: 12 }}>
          <Field id="g1" label="Owner"><select id="g1" className="in" value={e.owner_email} onChange={set('owner_email')}>{owners.map((p) => <option key={p.id} value={p.id}>{p.label}</option>)}</select></Field>
          <Field id="g2" label="Severity"><select id="g2" className="in" value={e.severity} onChange={set('severity')}>{(['critical', 'high', 'medium', 'low'] as Sev[]).map((s) => <option key={s} value={s}>{s[0].toUpperCase() + s.slice(1)}</option>)}</select></Field>
          <Field id="g3" label="Due date"><input id="g3" type="date" className="in" value={e.due_date} onChange={set('due_date')} /></Field>
          <div style={{ gridColumn: '1 / -1' }}><Field id="g4" label="Reason"><textarea id="g4" className="in" value={e.reason} onChange={set('reason')} /></Field></div>
        </div>} />
    </>
  )
}

function DraftCard({ p }: { p: PolicyDraft }) {
  const [t, setT] = useState(p.proposed_text)
  return (
    <>
      <span className="muted small">Changes <b style={{ fontWeight: 500 }}>{p.policy_section_id}</b> · {p.policy_name} (owner {p.owner})</span>
      <div className="panel"><Redline before={p.current_text} after={t} /></div>
      <span className="small muted">{p.change_summary}</span>
      <DecisionPanel key={p.id} entityType="policy_draft" entityId={p.id} edits={{ proposed_text: t }} hasChanges={t !== p.proposed_text}
        editFields={<Field id="p1" label="Proposed wording"><textarea id="p1" className="in" style={{ minHeight: 140 }} value={t} onChange={(ev) => setT(ev.target.value)} /></Field>} />
    </>
  )
}

export default function Review() {
  const q = useQuery({ queryKey: ['queue'], queryFn: () => api.get<{ count: number; items: QueueItem[] }>('/api/review/queue'), refetchInterval: 20000 })
  const [sel, setSel] = useState<string | null>(null)
  if (q.isPending) return <Loading />
  if (q.isError) return <ErrorBox error={q.error} retry={() => void q.refetch()} />
  const items = q.data.items
  if (items.length === 0) return <><PageHeader title="Review Queue" /><Empty title="All caught up">Nothing is waiting for review. New AI findings appear here when a circular is analysed.<div style={{ marginTop: 12 }}><Link className="btn btn-p" to="/upload">Upload Compliance Notice</Link></div></Empty></>
  const cur = items.find((i) => i.id === sel) ?? items[0]
  const obl = cur.kind === 'obligation' ? cur.data : cur.kind === 'gap' ? cur.data.obligation : null
  const cite = cur.kind === 'policy_draft' ? cur.data.cite : cur.data.cite
  const quote = obl?.source_quote ?? ''
  return (
    <>
      <PageHeader title="Review Queue" sub={`${q.data.count} AI findings waiting for you · lowest confidence first · nothing reaches an owner until you approve it`}><ApproveAll /></PageHeader>
      <div className="split">
        <nav className="a card" aria-label="Pending items" style={{ flex: '1 1 300px', maxWidth: 380 }}>
          <div className="card-h"><h2 className="ct">Pending</h2><span className="chip st-p">{items.length}</span></div>
          <div style={{ maxHeight: '70vh', overflow: 'auto' }}>
            {items.map((i) => (
              <button key={i.id} className={`list-btn ${i.id === cur.id ? 'on' : ''}`} onClick={() => setSel(i.id)}>
                <div className="row" style={{ justifyContent: 'space-between' }}><span className="id">{i.id}</span><ConfChip conf={i.confidence} /></div>
                <span style={{ fontWeight: 500 }}>{i.title.length > 90 ? i.title.slice(0, 90) + '…' : i.title}</span>
                <div className="row small muted"><span>{KIND[i.kind]}</span><span>· {i.source}</span>{i.unverified && <span className="unv">Unverified</span>}</div>
              </button>
            ))}
          </div>
        </nav>
        <section className="b card">
          <div className="card-h">
            <div className="col" style={{ gap: 2 }}><span className="lbl">{cur.id} · {KIND[cur.kind]}{obl ? ` from ${obl.id}` : ''}</span><h2 className="ct" style={{ fontSize: 18 }}>{cur.title}</h2></div>
            <div className="row"><AiLabel text="AI draft — pending compliance officer review" /><ConfChip conf={cur.confidence} /></div>
          </div>
          <div className="card-b" style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit,minmax(min(360px,100%),1fr))', gap: 24, alignItems: 'start' }}>
            <div className="col" style={{ gap: 12 }}>
              <span className="lbl">Regulator says</span>
              {obl ? <blockquote className="quote">“… <ClauseText text={obl.clause_text ?? quote} quote={quote} /> …”</blockquote> : <blockquote className="quote">{cur.kind === 'policy_draft' ? 'Based on the obligation cited below.' : ''}</blockquote>}
              {cite && <div className="row"><CiteChip cite={cite} /><Verified ok={cite.verified} /><a className="small" href={pdfUrl(cite.circular_id, cite.page)} target="_blank" rel="noreferrer">Open PDF p.{cite.page}</a></div>}
              {cur.unverified && <div role="alert" className="small" style={{ color: '#DA2D2C' }}>The quoted text was not found in the PDF. Approval is blocked until you edit the quote to match the source, or reject this finding.</div>}
              {obl && <span className="small muted"><b style={{ fontWeight: 500 }}>Why this confidence ·</b> {obl.confidence_rationale}</span>}
            </div>
            <div className="col" style={{ gap: 12 }}>
              <span className="lbl">AI interpretation</span>
              {cur.kind === 'obligation' && <ObligationCard o={cur.data} />}
              {cur.kind === 'gap' && <GapCard g={cur.data} />}
              {cur.kind === 'policy_draft' && <DraftCard p={cur.data} />}
            </div>
          </div>
        </section>
      </div>
    </>
  )
}
