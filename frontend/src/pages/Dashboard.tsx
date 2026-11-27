import { useQuery } from '@tanstack/react-query'
import { Upload } from 'lucide-react'
import { Link } from 'react-router-dom'

import { api } from '../api/client'
import { useAuth } from '../auth'
import type { Dashboard as D, Sev } from '../api/types'
import { CircularsTable } from '../components/CircularsTable'
import { ErrorBox, Loading, PageHeader, SevChip } from '../components/ui'
import { fmtDate } from '../lib'

const COLORS: Record<Sev, string> = { critical: '#DA2D2C', high: '#EA9D00', medium: '#F4CB4E', low: '#8088A7' }

export default function Dashboard() {
  const { user } = useAuth()
  const q = useQuery({ queryKey: ['dashboard'], queryFn: () => api.get<D>('/api/dashboard'), refetchInterval: 15000 })
  if (q.isPending) return <Loading />
  if (q.isError) return <ErrorBox error={q.error} retry={() => void q.refetch()} />
  const d = q.data
  const max = Math.max(1, ...Object.values(d.gaps_by_severity))
  const first = (user?.name ?? '').split(' ')[0]
  const hr = new Date().getHours()
  const hello = hr < 12 ? 'Good morning' : hr < 17 ? 'Good afternoon' : 'Good evening'
  const allClear = d.total_obligations > 0 && d.open_gaps === 0
  return (
    <div className="dash">
      <PageHeader title={first ? `${hello}, ${first}` : 'Compliance dashboard'} sub={`${allClear ? 'Everything is under control. ' : ''}Regulatory change across RBI, SEBI, IRDAI and MeitY (DPDP) · as of ${fmtDate(d.as_of)}`}>
        <Link className="btn btn-g" to="/review">Open Review Queue</Link>
        <Link className="btn btn-p" to="/upload"><Upload className="i" aria-hidden />Upload Compliance Notice</Link>
      </PageHeader>
      <section className="kpis" aria-label="Key figures">
        <div className="card kpi kpi-blue"><span className="lbl">Obligations needing action</span><span className="n">{d.open_obligations}</span><span className="small muted">of {d.total_obligations} extracted, across {d.circulars.length} circulars</span></div>
        <Link className="card kpi kpi-honey" to="/review" style={{ textDecoration: 'none', color: 'inherit' }}>
          <span className="lbl">Pending review</span><span className="n">{d.pending_review}</span><span className={`chip ${d.low_confidence_pending ? 'st-p' : 'st-n'}`} style={{ alignSelf: 'flex-start' }}>{d.low_confidence_pending} low confidence</span>
        </Link>
        <div className={`card kpi ${d.critical_open ? 'kpi-alert' : 'kpi-ok'}`}><span className="lbl">Critical gaps</span><span className="n" style={{ color: d.critical_open ? '#DA2D2C' : undefined }}>{d.critical_open}</span>{d.critical_open ? <span><SevChip sev="critical" /></span> : <span className="chip kpi-chip-ok" style={{ alignSelf: 'flex-start' }}>All clear</span>}</div>
        <div className={`card kpi ${d.overdue_actions ? 'kpi-alert' : 'kpi-ok'}`}><span className="lbl">Overdue actions</span><span className="n" style={{ color: d.overdue_actions ? '#DA2D2C' : undefined }}>{d.overdue_actions}</span>{d.overdue_actions ? <span className="small overdue">{d.overdue_first}</span> : <span className="chip kpi-chip-ok" style={{ alignSelf: 'flex-start' }}>On track</span>}</div>
      </section>
      <section className="card">
        <div className="card-h"><h2 className="ct">Compliance Notice</h2><Link className="btn btn-g btn-sm" to="/upload">Upload Compliance Notice</Link></div>
        <CircularsTable rows={d.circulars} />
      </section>
      <div className="g2">
        <section className="card">
          <div className="card-h"><h2 className="ct">Open gaps by severity</h2><span className="small muted">{d.open_gaps} open</span></div>
          <div className="card-b col" style={{ gap: 14 }}>
            {(['critical', 'high', 'medium', 'low'] as Sev[]).map((s) => (
              <div key={s} style={{ display: 'grid', gridTemplateColumns: '80px minmax(0,1fr) 32px', alignItems: 'center', gap: 12 }}>
                <span style={{ display: 'flex', justifyContent: 'center' }}><SevChip sev={s} /></span>
                <div className="bar" style={{ height: 14, borderRadius: 4 }}><div style={{ width: `${(d.gaps_by_severity[s] / max) * 100}%`, background: COLORS[s], borderRadius: 4 }} /></div>
                <span style={{ textAlign: 'right', fontVariantNumeric: 'tabular-nums' }}>{d.gaps_by_severity[s]}</span>
              </div>
            ))}
          </div>
        </section>
        <section className="card">
          <div className="card-h"><h2 className="ct">Due in the next 30 days</h2><Link className="small" to="/gaps?tab=actions">All actions</Link></div>
          {d.due_soon.length === 0 ? <div className="card-b muted">{allClear ? 'All caught up. Nothing is due in the next 30 days.' : 'Nothing due yet. Approve gaps in the Review Queue to issue actions to owners.'}</div> : d.due_soon.map((x) => (
            <div key={x.id} style={{ display: 'flex', flexWrap: 'wrap', alignItems: 'center', gap: 12, padding: '12px 20px', borderBottom: '1px solid #CBD0E5' }}>
              <span className="id">{x.id}</span><span style={{ flex: '1 1 200px', minWidth: 0 }}>{x.title}</span>
              {x.severity ? <SevChip sev={x.severity} /> : null}
              <span className="small muted">{x.owner}</span>
              <span className={`due ${x.overdue ? 'overdue' : ''}`}>{fmtDate(x.due_date)} <span>{x.rel}</span></span>
            </div>
          ))}
        </section>
      </div>
    </div>
  )
}
