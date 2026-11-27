import { Eye } from 'lucide-react'
import type { CSSProperties } from 'react'
import { Link } from 'react-router-dom'

import type { CircularRow } from '../api/types'
import { DeleteCircular } from './DeleteCircular'
import { regColor } from './regColor'

const ST: Record<string, string> = { Reviewed: 'st-a', 'In review': 'st-p', 'Awaiting review': 'st-p', Analysing: 'st-e', Error: 'st-r', 'Not analysed': 'st-n', 'Applicability check': 'st-n' }

export function CircularsTable({ rows, canDelete = false }: { rows: CircularRow[]; canDelete?: boolean }) {
  return (
    <div className="tbox">
      <table className="t nt">
        <thead><tr><th>Circular</th><th>Regulator</th><th>Obligations</th><th>Gaps C / H / M / L</th><th>Approved</th><th>Status</th><th style={{ textAlign: 'right' }}>Actions</th></tr></thead>
        <tbody>
          {rows.map((r) => {
            const pct = r.obligations ? Math.round((r.approved / r.obligations) * 100) : 0
            return (
              <tr key={r.id} style={{ '--reg': regColor(r.regulator) } as CSSProperties}>
                <td><Link className="nt-title" to={`/circulars/${r.id}`} title={r.title}>{r.title}</Link><div className="small muted nt-ref" title={r.reference_no}>{r.reference_no}</div></td>
                <td><span className={`reg reg-${r.regulator.toLowerCase()}`}>{r.regulator}</span></td>
                <td><span className="nt-n">{r.obligations || '—'}</span></td>
                <td><div className="row" style={{ gap: 4, flexWrap: 'nowrap' }}>
                  {([['c', 'C', r.gaps.critical], ['h', 'H', r.gaps.high], ['m', 'M', r.gaps.medium], ['l', 'L', r.gaps.low]] as const).map(([k, l, n]) => <span key={k} className={`chip sev-${k} nt-gap ${n === 0 ? 'zero' : ''}`}>{l} {n}</span>)}
                </div></td>
                <td><div className="col" style={{ gap: 6, minWidth: 130 }}><span className="row" style={{ justifyContent: 'space-between' }}><span>{r.approved} / {r.obligations}</span><span className="small muted">{pct}%</span></span><div className="bar nt-bar"><div style={{ width: `${pct}%`, background: pct === 100 ? '#14CBDE' : '#3C2CDA' }} /></div></div></td>
                <td><span className={`chip nt-st ${ST[r.status_label] ?? 'st-n'}`}>{r.status_label}</span></td>
                <td><div className="row" style={{ gap: 8, justifyContent: 'flex-end', flexWrap: 'nowrap' }}>
                  <Link className="btn btn-o btn-sm" to={`/circulars/${r.id}`} aria-label={`View ${r.title}`}><Eye className="i i-sm" aria-hidden />View</Link>
                  {canDelete && r.status_label !== 'Analysing' && <DeleteCircular id={r.id} title={r.title} />}
                </div></td>
              </tr>
            )
          })}
        </tbody>
      </table>
    </div>
  )
}
