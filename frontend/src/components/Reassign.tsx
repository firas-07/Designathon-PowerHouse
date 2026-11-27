import { useMutation, useQueryClient } from '@tanstack/react-query'
import { UserRoundPlus } from 'lucide-react'
import { useState } from 'react'

import { api } from '../api/client'
import type { Action } from '../api/types'
import { useToast } from '../toast'
import { useAssignees } from './useAssignees'
import { Spin } from './ui'


/** Change the owner of one action. */
export function ReassignOne({ a }: { a: Action }) {
  const qc = useQueryClient()
  const toast = useToast()
  const people = useAssignees()
  const [to, setTo] = useState('')
  const m = useMutation({
    mutationFn: () => api.post(`/api/actions/${a.id}/reassign`, { owner_email: to }),
    onSuccess: () => { toast(`${a.id} reassigned.`); setTo(''); void qc.invalidateQueries() },
    onError: (e) => toast((e as Error).message, 'error'),
  })
  if (a.status === 'closed' || a.status === 'cancelled') return null
  return (
    <div className="col" style={{ gap: 6 }}>
      <span className="lbl">Reassign this action</span>
      <div className="row" style={{ flexWrap: 'nowrap' }}>
        <select className="in" aria-label="New owner" value={to} onChange={(e) => setTo(e.target.value)}>
          <option value="">Choose a person…</option>
          {(people.data ?? []).filter((p) => p.id !== a.owner_email).map((p) => <option key={p.id} value={p.id}>{p.label}</option>)}
        </select>
        <button className="btn btn-o" disabled={!to || m.isPending} onClick={() => m.mutate()}>{m.isPending && <Spin />}Reassign</button>
      </div>
    </div>
  )
}

/** Move all open actions from one owner to another, e.g. placeholder owners to a real employee. */
export function ReassignBulk({ actions }: { actions: Action[] }) {
  const qc = useQueryClient()
  const toast = useToast()
  const people = useAssignees()
  const [open, setOpen] = useState(false)
  const [from, setFrom] = useState('')
  const [to, setTo] = useState('')
  const owners = Object.values(actions.filter((a) => a.status !== 'closed' && a.status !== 'cancelled').reduce<Record<string, { id: string; name: string; n: number }>>((acc, a) => {
    acc[a.owner_email] = acc[a.owner_email] ?? { id: a.owner_email, name: a.owner, n: 0 }
    acc[a.owner_email].n += 1
    return acc
  }, {}))
  const m = useMutation({
    mutationFn: () => api.post<{ moved: number; to: string }>('/api/actions/reassign-bulk', { from_email: from, to_email: to }),
    onSuccess: (r) => { toast(`${r.moved} actions moved to ${r.to}.`); setOpen(false); setFrom(''); setTo(''); void qc.invalidateQueries() },
    onError: (e) => toast((e as Error).message, 'error'),
  })
  const n = owners.find((o) => o.id === from)?.n ?? 0
  return (
    <>
      <button className="btn btn-o btn-sm" onClick={() => setOpen(true)}><UserRoundPlus className="i i-sm" aria-hidden />Reassign owners</button>
      {open && (
        <>
          <div className="scrim" style={{ zIndex: 40 }} onClick={() => setOpen(false)} />
          <div role="dialog" aria-modal="true" aria-labelledby="rb-t" className="card card-b col" style={{ position: 'fixed', top: '50%', left: '50%', transform: 'translate(-50%,-50%)', width: 'min(480px, calc(100% - 32px))', zIndex: 41, gap: 14 }}>
            <h2 id="rb-t" className="ct">Reassign owners</h2>
            <span className="small muted">Move all open actions from one person to another. Each change is recorded in the Audit Trail.</span>
            <div className="field"><label htmlFor="rb-f">From</label>
              <select id="rb-f" className="in" value={from} onChange={(e) => setFrom(e.target.value)}>
                <option value="">Choose the current owner…</option>
                {owners.map((o) => <option key={o.id} value={o.id}>{o.name} · {o.n} open</option>)}
              </select></div>
            <div className="field"><label htmlFor="rb-t2">To</label>
              <select id="rb-t2" className="in" value={to} onChange={(e) => setTo(e.target.value)}>
                <option value="">Choose the new owner…</option>
                {(people.data ?? []).filter((p) => p.id !== from).map((p) => <option key={p.id} value={p.id}>{p.label}</option>)}
              </select></div>
            <div className="row" style={{ justifyContent: 'flex-end' }}>
              <button className="btn btn-g" onClick={() => setOpen(false)}>Cancel</button>
              <button className="btn btn-p" disabled={!from || !to || m.isPending} onClick={() => m.mutate()}>{m.isPending && <Spin />}{n ? `Move ${n} actions` : 'Move actions'}</button>
            </div>
          </div>
        </>
      )}
    </>
  )
}

/** Close every action whose evidence has been submitted, after an explicit confirmation. Each one is audited individually. */
export function VerifyAll({ count }: { count: number }) {
  const qc = useQueryClient()
  const toast = useToast()
  const [open, setOpen] = useState(false)
  const [ack, setAck] = useState(false)
  const m = useMutation({
    mutationFn: () => api.post<{ verified: number }>('/api/actions/verify-all', {}),
    onSuccess: (r) => { toast(`${r.verified} actions verified and closed.`); setOpen(false); setAck(false); void qc.invalidateQueries() },
    onError: (e) => toast((e as Error).message, 'error'),
  })
  if (count === 0) return null
  return (
    <>
      <button className="btn btn-p btn-sm" onClick={() => setOpen(true)}>Verify all ({count})</button>
      {open && (
        <>
          <div className="scrim" style={{ zIndex: 40 }} onClick={() => !m.isPending && setOpen(false)} />
          <div role="alertdialog" aria-modal="true" aria-labelledby="va-t" className="card card-b col" style={{ position: 'fixed', top: '50%', left: '50%', transform: 'translate(-50%,-50%)', width: 'min(480px, calc(100% - 32px))', zIndex: 41, gap: 14 }}>
            <h2 id="va-t" className="ct">Verify all {count} actions?</h2>
            <span className="small" style={{ lineHeight: 1.55 }}>This marks every action that has submitted evidence as <b style={{ fontWeight: 500 }}>Closed, verified by you</b>. Each one is recorded separately in the Audit Trail with the note "Bulk verified". It cannot be undone from the screen.</span>
            <label className="row" style={{ gap: 8, alignItems: 'flex-start' }}><input type="checkbox" checked={ack} onChange={(e) => setAck(e.target.checked)} style={{ marginTop: 3 }} /><span className="small">I have reviewed the evidence, or I am running a demo.</span></label>
            <div className="row" style={{ justifyContent: 'flex-end' }}>
              <button className="btn btn-g" autoFocus onClick={() => setOpen(false)} disabled={m.isPending}>Cancel</button>
              <button className="btn btn-p" disabled={!ack || m.isPending} onClick={() => m.mutate()}>{m.isPending && <Spin />}Verify {count} actions</button>
            </div>
          </div>
        </>
      )}
    </>
  )
}
