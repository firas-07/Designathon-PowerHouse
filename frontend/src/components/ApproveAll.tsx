import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { CheckCheck } from 'lucide-react'
import { useEffect, useState } from 'react'

import { api } from '../api/client'
import { useToast } from '../toast'
import { Spin } from './ui'

interface Plan { obligations: string[]; gaps: string[]; policy_changes: string[]; sections_changed: number; overlapping_sections: number; skipped_unverified: number }
interface Result { approved_obligations: number; approved_gaps: number; approved_policy_changes: number; sections_changed: number; actions_issued: number; skipped_unverified: number; failed: string[] }

/** Officer-initiated bulk approval, with an exact preview and a confirmation. Every item is still recorded one by one in the Audit Trail. */
export function ApproveAll() {
  const qc = useQueryClient()
  const toast = useToast()
  const [open, setOpen] = useState(false)
  const [result, setResult] = useState<Result | null>(null)
  const [ack, setAck] = useState(false)
  const plan = useQuery({ queryKey: ['bulk-preview'], enabled: open, queryFn: () => api.get<Plan>('/api/review/bulk-preview'), staleTime: 0 })
  const run = useMutation({
    mutationFn: () => api.post<Result>('/api/reviews/approve-all', {}),
    onSuccess: (r) => { setResult(r); void qc.invalidateQueries(); toast(`Approved ${r.approved_obligations} obligations, ${r.approved_gaps} gaps and ${r.approved_policy_changes} policy changes.`) },
    onError: (e) => toast((e as Error).message, 'error'),
  })
  const close = () => { setOpen(false); setResult(null); setAck(false); run.reset() }
  useEffect(() => {
    if (!open) return
    const k = (e: KeyboardEvent) => { if (e.key === 'Escape' && !run.isPending) close() }
    window.addEventListener('keydown', k)
    return () => window.removeEventListener('keydown', k)
  })
  const p = plan.data
  const n = p ? p.obligations.length + p.gaps.length + p.policy_changes.length : 0
  const needsAck = (p?.policy_changes.length ?? 0) > 0
  return (
    <>
      <button className="btn btn-p" onClick={() => setOpen(true)}><CheckCheck className="i" aria-hidden />Approve all</button>
      {open && (
        <>
          <div className="scrim" style={{ zIndex: 40 }} onClick={() => !run.isPending && close()} />
          <div role="alertdialog" aria-modal="true" aria-labelledby="aa-t" className="card card-b col" style={{ position: 'fixed', top: '50%', left: '50%', transform: 'translate(-50%,-50%)', width: 'min(520px, calc(100% - 32px))', zIndex: 41, gap: 14 }}>
            <h2 id="aa-t" className="ct">{result ? 'Done' : 'Approve all pending findings?'}</h2>
            {result ? (
              <div className="col" style={{ gap: 8 }}>
                <span>Approved <b style={{ fontWeight: 500 }}>{result.approved_obligations}</b> obligations, <b style={{ fontWeight: 500 }}>{result.approved_gaps}</b> gaps and <b style={{ fontWeight: 500 }}>{result.approved_policy_changes}</b> policy changes. <b style={{ fontWeight: 500 }}>{result.actions_issued}</b> actions were issued to their owners, and <b style={{ fontWeight: 500 }}>{result.sections_changed}</b> policy sections were updated.</span>
                {result.skipped_unverified > 0 && <span className="small muted">Left in the queue for you: {result.skipped_unverified} with an unverified citation.</span>}
                {result.failed.length > 0 && <div className="panel small" role="alert">Could not approve {result.failed.length}: {result.failed.join(' · ')}</div>}
                <div className="row" style={{ justifyContent: 'flex-end' }}><button className="btn btn-p" onClick={close}>Close</button></div>
              </div>
            ) : plan.isPending ? <span className="muted row"><Spin />Checking what can be approved…</span> : (
              <>
                <div className="col small" style={{ gap: 8, lineHeight: 1.55 }}>
                  <span>This approves <b style={{ fontWeight: 500 }}>{p?.obligations.length ?? 0} obligations</b>, <b style={{ fontWeight: 500 }}>{p?.gaps.length ?? 0} gaps</b> and <b style={{ fontWeight: 500 }}>{p?.policy_changes.length ?? 0} policy changes</b>. Approved gaps send their action to the owner as a task.</span>
                  <span>Each item is recorded one by one in the Audit Trail under your name, with the note "Bulk approved".</span>
                  {needsAck && (
                    <div className="panel col" style={{ gap: 6 }}>
                      <b style={{ fontWeight: 500 }}>Policy text will change</b>
                      <span>Approving policy changes rewrites the live policy handbook: {p?.sections_changed} sections get new versions.{(p?.overlapping_sections ?? 0) > 0 ? ` ${p?.overlapping_sections} of them have several proposed rewrites; they are applied lowest confidence first, so the most confident wording is the one left in force. The others stay visible as earlier versions in the Audit Trail.` : ''}</span>
                      <label className="row" style={{ gap: 8, alignItems: 'flex-start' }}><input type="checkbox" checked={ack} onChange={(e) => setAck(e.target.checked)} style={{ marginTop: 3 }} /><span>I understand the policy handbook will be updated.</span></label>
                    </div>)}
                  {p && p.skipped_unverified > 0 && <div className="panel"><b style={{ fontWeight: 500 }}>Not included:</b> {p.skipped_unverified} items with an unverified citation (fix the quote first).</div>}
                </div>
                <div className="row" style={{ justifyContent: 'flex-end' }}>
                  <button className="btn btn-g" autoFocus onClick={close} disabled={run.isPending}>Cancel</button>
                  <button className="btn btn-p" disabled={n === 0 || run.isPending || (needsAck && !ack)} onClick={() => run.mutate()}>{run.isPending && <Spin />}Approve {n} items</button>
                </div>
              </>
            )}
          </div>
        </>
      )}
    </>
  )
}
