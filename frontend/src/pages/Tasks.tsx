import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useRef, useState } from 'react'
import { Link } from 'react-router-dom'

import { api } from '../api/client'
import type { Action } from '../api/types'
import { useToast } from '../toast'
import { CiteChip, Due, Empty, ErrorBox, Loading, PageHeader, Redline, SevChip, Spin } from '../components/ui'
import { ACTION_LABEL, fmtDate, fmtSize } from '../lib'

function Task({ a }: { a: Action }) {
  const qc = useQueryClient()
  const toast = useToast()
  const file = useRef<HTMLInputElement>(null)
  const [note, setNote] = useState(a.owner_note)
  const refresh = () => void qc.invalidateQueries()
  const err = (e: unknown) => toast(e instanceof Error ? e.message : 'Failed', 'error')
  const patch = useMutation({ mutationFn: (b: object) => api.patch(`/api/actions/${a.id}`, b), onSuccess: refresh, onError: err })
  const up = useMutation({ mutationFn: (f: File) => api.upload(`/api/actions/${a.id}/evidence`, f), onSuccess: () => { toast('Evidence added.'); refresh() }, onError: err })
  const rm = useMutation({ mutationFn: (id: string) => api.del(`/api/evidence/${id}`), onSuccess: refresh, onError: err })
  const submit = useMutation({ mutationFn: () => api.post(`/api/actions/${a.id}/submit`), onSuccess: () => { toast(`${a.id} submitted to Compliance for verification.`); refresh() }, onError: err })
  const locked = a.status === 'evidence_submitted' || a.status === 'closed'
  const change = a.approved_policy_changes[0]
  return (
    <section className="card">
      <div className="card-h"><div className="row"><span className="id">{a.id}</span>{a.severity && <SevChip sev={a.severity} />}<span className={`chip ${a.status === 'closed' ? 'st-a' : locked ? 'st-e' : 'st-p'}`}>{ACTION_LABEL[a.status]}</span></div>
        <Due date={fmtDate(a.due_date)} rel={a.due_rel} overdue={a.overdue} /></div>
      <div className="card-b col" style={{ gap: 16 }}>
        <h2 className="ct" style={{ fontSize: 18 }}>{a.title}</h2>
        <span>{a.description}</span>
        <div className="panel col" style={{ gap: 8 }}><span className="lbl">Why this is required</span><span>{a.why}</span>{a.cite && <div><CiteChip cite={a.cite} /></div>}</div>
        {change && <div className="col" style={{ gap: 6 }}><span className="lbl">Approved policy change · {change.policy_section_id}</span><div className="panel"><Redline before="" after={change.proposed_text} /></div></div>}
        <div className="row"><div className="field" style={{ width: 200 }}><label htmlFor={`s-${a.id}`}>Status</label>
          {locked ? <span className="chip st-n" style={{ height: 40 }}>{ACTION_LABEL[a.status]}</span> : <select id={`s-${a.id}`} className="in" value={a.status === 'issued' ? 'issued' : 'in_progress'} onChange={(e) => patch.mutate({ status: e.target.value })}><option value="issued">Issued</option><option value="in_progress">In progress</option></select>}</div>
          <div className="field" style={{ flex: 1, minWidth: 240 }}><label htmlFor={`n-${a.id}`}>Note to Compliance (optional)</label>
            <input id={`n-${a.id}`} className="in" disabled={locked} value={note} onChange={(e) => setNote(e.target.value)} onBlur={() => { if (note !== a.owner_note) patch.mutate({ note }) }} /></div></div>
        <div className="col" style={{ gap: 8 }}><span className="lbl">Evidence · PDF, DOCX, XLSX or images up to 25 MB each</span>
          {a.evidence.length === 0 ? <span className="muted small">No evidence yet. Upload the approved procedure and any templates.</span> : a.evidence.map((e) => (
            <div className="row" key={e.id} style={{ justifyContent: 'space-between' }}><a href={`/api/evidence/${e.id}/download`}>{e.filename}</a>
              <span className="row"><span className="small muted">{fmtSize(e.size)}</span>{!locked && <button className="btn btn-g btn-sm" onClick={() => rm.mutate(e.id)}>Remove</button>}</span></div>))}
        </div>
        <div className="row" style={{ justifyContent: 'space-between' }}>
          <span className="small muted">{a.status === 'closed' ? `Verified by ${a.verified_by}.` : a.status === 'evidence_submitted' ? 'Submitted. Compliance will verify the evidence.' : a.evidence.length ? `${a.evidence.length} file(s) ready to submit.` : 'Add at least one evidence file to submit.'}</span>
          {!locked && <div className="row"><input ref={file} type="file" hidden onChange={(e) => { const f = e.target.files?.[0]; if (f) up.mutate(f); e.target.value = '' }} />
            <button className="btn btn-o" disabled={up.isPending} onClick={() => file.current?.click()}>{up.isPending && <Spin />}Upload evidence</button>
            <button className="btn btn-p" disabled={!a.evidence.length || submit.isPending} onClick={() => submit.mutate()}>{submit.isPending && <Spin />}Submit for verification</button></div>}
        </div>
      </div>
    </section>
  )
}

export default function Tasks() {
  const q = useQuery({ queryKey: ['mytasks'], queryFn: () => api.get<Action[]>('/api/my/tasks'), refetchInterval: 15000 })
  if (q.isPending) return <Loading />
  if (q.isError) return <ErrorBox error={q.error} retry={() => void q.refetch()} />
  const open = q.data.filter((a) => a.status !== 'closed')
  return (
    <>
      <PageHeader title="My Tasks" sub={`Actions assigned to you. Each one was approved by Compliance. ${open.length} open · ${q.data.length - open.length} completed`} />
      {q.data.length === 0 ? <Empty title="No tasks assigned to you">Tasks appear here after a compliance officer approves a gap that you own. You can still use <Link to="/ask">Ask Hexa Guard</Link>.</Empty> : q.data.map((a) => <Task key={a.id} a={a} />)}
    </>
  )
}
