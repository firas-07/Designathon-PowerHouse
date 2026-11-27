import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'

import { api } from '../api/client'
import type { PolicyGroup } from '../api/types'
import { ErrorBox, Loading, PageHeader } from '../components/ui'
import { fmtDate } from '../lib'

export default function Policies() {
  const q = useQuery({ queryKey: ['policies'], queryFn: () => api.get<PolicyGroup[]>('/api/policies') })
  const [term, setTerm] = useState('')
  const [open, setOpen] = useState<string | null>(null)
  if (q.isPending) return <Loading />
  if (q.isError) return <ErrorBox error={q.error} />
  const t = term.trim().toLowerCase()
  const rows = q.data.filter((p) => !t || `${p.id} ${p.name} ${p.owner} ${p.sections.map((s) => s.heading + ' ' + s.text).join(' ')}`.toLowerCase().includes(t))
  return (
    <>
      <PageHeader title="Published policies" sub="The approved versions in force today. Read only." />
      <div className="field" style={{ maxWidth: 420 }}><label htmlFor="ps">Search policies</label><input id="ps" className="in" value={term} onChange={(e) => setTerm(e.target.value)} placeholder="e.g. incident, consent, retention" /></div>
      {rows.length === 0 && <div className="card card-b muted">No published policy matches “{term}”. Try another word, or use Ask Hexa Guard.</div>}
      {rows.map((p) => (
        <section className="card" key={p.id}>
          <button className="list-btn" style={{ flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center' }} aria-expanded={open === p.id} onClick={() => setOpen(open === p.id ? null : p.id)}>
            <span className="row"><span className="id">{p.id}</span><span style={{ fontWeight: 500 }}>{p.name}</span><span className="small muted">Owner {p.owner}</span></span>
            <span className="row"><span className="chip st-n">v{p.version}</span><span className="small muted">Approved {fmtDate(p.approved)}</span></span>
          </button>
          {(open === p.id || !!t) && p.sections.map((s) => <div key={s.id} style={{ padding: '12px 20px', borderTop: '1px solid #CBD0E5' }}><div className="row"><span className="id">{s.id}</span><b style={{ fontWeight: 500 }}>{s.heading}</b></div><p style={{ margin: '6px 0 0' }}>{s.text}</p></div>)}
        </section>
      ))}
    </>
  )
}
