import { useMutation, useQueryClient } from '@tanstack/react-query'
import { Check, Pencil, X } from 'lucide-react'
import { useEffect, useState, type ReactNode } from 'react'

import { api } from '../api/client'
import { Spin } from './ui'
import { useToast } from '../toast'

type Mode = 'view' | 'edit' | 'reject'
interface Result { review_id: string; entity_id: string; review_status: string; effects: string[] }
const VERB = { edit: 'save your edits', reject: 'reject' } as const

/** Approve / Edit / Reject with required comments (Golden Rule 4). Owns its own mode + comment state; mount with key={entityId}. */
export function DecisionPanel({ entityType, entityId, edits, editFields, hasChanges, onDone }: {
  entityType: 'obligation' | 'gap' | 'policy_draft'; entityId: string; edits: Record<string, string>
  editFields: ReactNode; hasChanges: boolean; onDone?: () => void
}) {
  const qc = useQueryClient()
  const toast = useToast()
  const [mode, setMode] = useState<Mode>('view')
  const [comment, setComment] = useState('')
  const m = useMutation({
    mutationFn: (decision: 'approve' | 'edit' | 'reject') => api.post<Result>('/api/reviews', {
      entity_type: entityType, entity_id: entityId, decision, comment, edits: decision === 'edit' ? edits : undefined,
    }),
    onSuccess: (r, decision) => {
      const label = { approve: 'approved', edit: 'edited and approved', reject: 'rejected' }[decision]
      toast(`${entityId} ${label}.${r.effects.length ? ' ' + r.effects.join(' · ') + '.' : ''}`)
      void qc.invalidateQueries()
      onDone?.()
    },
    onError: (e) => toast(e instanceof Error ? e.message : 'Failed', 'error'),
  })
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const t = e.target as HTMLElement
      if (['INPUT', 'TEXTAREA', 'SELECT'].includes(t.tagName) || e.metaKey || e.ctrlKey || e.altKey || mode !== 'view' || m.isPending) return
      if (e.key === 'a') m.mutate('approve')
      if (e.key === 'e') setMode('edit')
      if (e.key === 'r') setMode('reject')
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  })
  const needs = mode !== 'view' && comment.trim().length === 0
  return (
    <div className="col" style={{ gap: 14 }}>
      {mode === 'edit' && <div className="col" style={{ gap: 12 }}>{editFields}</div>}
      {mode !== 'view' && (
        <div className="field"><label htmlFor="cmt">Comment <span className="req">(required to {mode === 'edit' ? VERB.edit : VERB.reject})</span></label>
          <textarea id="cmt" className="in" value={comment} onChange={(e) => setComment(e.target.value)} placeholder={mode === 'reject' ? 'Why is this finding wrong or not applicable?' : 'What did you change, and why?'} /></div>
      )}
      <div className="row" style={{ justifyContent: 'space-between' }}>
        <span className="small muted">{mode === 'view' ? 'Shortcuts: A approve · E edit · R reject' : 'Your decision is written to the audit trail.'}</span>
        <div className="row">
          {mode === 'view' ? (<>
            <button className="btn btn-r" onClick={() => setMode('reject')}><X className="i" aria-hidden />Reject <kbd>R</kbd></button>
            <button className="btn btn-o" onClick={() => setMode('edit')}><Pencil className="i" aria-hidden />Edit <kbd>E</kbd></button>
            <button className="btn btn-p" disabled={m.isPending} onClick={() => m.mutate('approve')}>{m.isPending && <Spin />}<Check className="i" aria-hidden />Approve <kbd>A</kbd></button>
          </>) : (<>
            <button className="btn btn-g" onClick={() => setMode('view')}>Cancel</button>
            {mode === 'edit' ? <button className="btn btn-p" disabled={needs || !hasChanges || m.isPending} onClick={() => m.mutate('edit')}>{m.isPending && <Spin />}Save edits &amp; approve</button>
              : <button className="btn btn-r" disabled={needs || m.isPending} onClick={() => m.mutate('reject')}>{m.isPending && <Spin />}Confirm reject</button>}
          </>)}
        </div>
      </div>
    </div>
  )
}
