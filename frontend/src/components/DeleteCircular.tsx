import { useMutation, useQueryClient } from '@tanstack/react-query'
import { Trash2 } from 'lucide-react'
import { useEffect, useState } from 'react'

import { api } from '../api/client'
import { useToast } from '../toast'
import { Spin } from './ui'

type Result = { deleted: string; obligations: number; gaps: number; actions: number; policy_changes: number }

/** Delete a circular and everything derived from it, after an explicit confirmation. */
export function DeleteCircular({ id, title, label, onDeleted }: { id: string; title: string; label?: string; onDeleted?: () => void }) {
  const qc = useQueryClient()
  const toast = useToast()
  const [ask, setAsk] = useState(false)
  const del = useMutation({
    mutationFn: () => api.del<Result>(`/api/circulars/${id}`),
    onSuccess: (r) => {
      setAsk(false)
      toast(`Deleted ${id}: ${r.obligations} obligations, ${r.gaps} gaps and ${r.actions} actions removed.`)
      void qc.invalidateQueries()
      onDeleted?.()
    },
    onError: (e) => toast((e as Error).message, 'error'),
  })
  useEffect(() => {
    if (!ask) return
    const k = (e: KeyboardEvent) => { if (e.key === 'Escape') setAsk(false) }
    window.addEventListener('keydown', k)
    return () => window.removeEventListener('keydown', k)
  }, [ask])
  return (
    <>
      <button type="button" className={label ? 'btn btn-g' : 'btn btn-g btn-sm'} style={{ color: '#DA2D2C' }} aria-label={`Delete ${title}`} title="Delete circular" onClick={() => setAsk(true)}>
        <Trash2 className="i" aria-hidden />{label}
      </button>
      {ask && (
        <>
          <div className="scrim" style={{ zIndex: 40 }} onClick={() => setAsk(false)} />
          <div role="alertdialog" aria-modal="true" aria-labelledby={`del-t-${id}`} aria-describedby={`del-d-${id}`} className="card card-b col"
            style={{ position: 'fixed', top: '50%', left: '50%', transform: 'translate(-50%,-50%)', width: 'min(460px, calc(100% - 32px))', zIndex: 41, gap: 12 }}>
            <h2 id={`del-t-${id}`} className="ct">Delete this circular?</h2>
            <p id={`del-d-${id}`} className="small" style={{ margin: 0 }}>
              <strong style={{ fontWeight: 500 }}>{title}</strong><br />
              This permanently removes the circular and everything made from it: its obligations, mappings, gaps, actions, uploaded evidence, policy-change drafts and review decisions.
              Policies that were already published stay as they are. The deletion is recorded in the Audit Trail.
            </p>
            <div className="row" style={{ justifyContent: 'flex-end' }}>
              <button className="btn btn-g" autoFocus onClick={() => setAsk(false)}>Cancel</button>
              <button className="btn btn-r" disabled={del.isPending} onClick={() => del.mutate()}>{del.isPending && <Spin />}Delete</button>
            </div>
          </div>
        </>
      )}
    </>
  )
}
