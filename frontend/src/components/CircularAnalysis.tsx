import { useQuery } from '@tanstack/react-query'
import { Check, Loader2, ShieldAlert, TriangleAlert } from 'lucide-react'
import { useEffect, useRef } from 'react'
import { Link } from 'react-router-dom'

import { api } from '../api/client'
import type { CircularRow, Progress, Sev } from '../api/types'
import { SEV_CLASS, SEV_LABEL } from '../lib'
import { Spin } from './ui'

const STEPS = [
  { title: 'Ingest', what: 'Reads the PDF and splits it into numbered clauses.', match: /ingested/i },
  { title: 'Applicability', what: 'Checks whether the circular applies to Hexa FinServ.', match: /applies|apply|applicab/i },
  { title: 'Obligations', what: 'Extracts each duty with its exact quote and clause.', match: /obligations? extracted/i },
  { title: 'Mapping', what: 'Matches each duty to your policies and controls.', match: /mapp/i },
  { title: 'Gaps', what: 'Flags what is missing, partial or outdated, with a severity.', match: /gaps? found/i },
  { title: 'Drafts', what: 'Drafts policy changes and actions for the owners.', match: /draft/i },
]
const SEVS: Sev[] = ['critical', 'high', 'medium', 'low']

const STATUS: Record<string, { label: string; cls: string }> = {
  new: { label: 'Ready to analyse', cls: 'st-n' },
  processing: { label: 'Analysing', cls: 'st-e' },
  analysed: { label: 'Finished', cls: 'st-a' },
  not_applicable: { label: 'May not apply', cls: 'st-p' },
  error: { label: 'Failed', cls: 'st-r' },
}

interface Props {
  circ: CircularRow
  status: string
  progress?: Progress
  analysing: boolean
  onAnalyse: (force: boolean) => void
}

export default function CircularAnalysis({ circ, status, progress: p, analysing, onAnalyse }: Props) {
  const running = status === 'processing'
  const finished = status === 'analysed'
  const step = finished ? STEPS.length : (p?.step ?? 0)
  const log = p?.log ?? []
  const pct = finished ? 100 : status === 'new' ? 0 : Math.round(((step + (running ? 0.4 : 0)) / STEPS.length) * 100)
  const stateOf = (i: number): 'done' | 'act' | 'todo' | 'stop' =>
    finished || step > i ? 'done' : running && step === i ? 'act' : (status === 'error' || status === 'not_applicable') && step === i ? 'stop' : 'todo'
  const detailOf = (i: number) => (stateOf(i) === 'done' ? log.find((l) => STEPS[i].match.test(l.text))?.text : undefined)

  const detail = useQuery({
    queryKey: ['circular-result', circ.id, status], enabled: finished || status === 'not_applicable',
    queryFn: () => api.get<CircularRow>(`/api/circulars/${circ.id}`),
  })
  const d = detail.data
  const verified = log.map((l) => /(\d+)\s+of\s+(\d+)\s+citations? verified/i.exec(l.text)).find(Boolean)
  const gapTotal = d ? SEVS.reduce((n, s) => n + (d.gaps?.[s] ?? 0), 0) : 0

  const logRef = useRef<HTMLDivElement>(null)
  useEffect(() => { const el = logRef.current; if (el) el.scrollTop = el.scrollHeight }, [log.length])

  const st = STATUS[status] ?? STATUS.new
  const current = STEPS[Math.min(step, STEPS.length - 1)].title

  return (
    <section className="card ca" aria-live="polite">
      <div className="card-h">
        <div className="col" style={{ gap: 2 }}>
          <h2 className="ct">Analysis</h2>
          <span className="small muted">
            {status === 'new' ? 'Six automatic steps. Nothing is final until a compliance officer approves it.' : finished ? 'All six steps finished.' : running ? `Step ${Math.min(step + 1, 6)} of 6 · ${current}` : `Stopped at step ${Math.min(step + 1, 6)} · ${current}`}
          </span>
        </div>
        <span className={`chip ${st.cls}`}>{running && <Loader2 className="i i-sm spin" aria-hidden />}{st.label}</span>
      </div>

      <div className="ca-bar" role="progressbar" aria-valuemin={0} aria-valuemax={100} aria-valuenow={pct} aria-label="Analysis progress">
        <span style={{ width: `${pct}%` }} className={status === 'error' ? 'bad' : ''} />
      </div>

      <div className="ca-grid">
        <ol className="ca-steps">
          {STEPS.map((s, i) => {
            const state = stateOf(i)
            const res = detailOf(i)
            return (
              <li key={s.title} className={`ca-step ${state}`}>
                <span className="ca-dot" aria-hidden>{state === 'done' ? <Check className="i i-sm" /> : state === 'act' ? <Loader2 className="i i-sm spin" /> : state === 'stop' ? <TriangleAlert className="i i-sm" /> : i + 1}</span>
                <div className="ca-body">
                  <div className="ca-title">{s.title}{state === 'act' && <span className="ca-now">Working…</span>}</div>
                  <p className="ca-what">{s.what}</p>
                  {res && <p className="ca-res">{res}</p>}
                </div>
              </li>
            )
          })}
        </ol>

        <div className="ca-log">
          <div className="ca-log-h">Activity log</div>
          <div className="ca-log-list" ref={logRef}>
            {log.length === 0 && <p className="muted small" style={{ margin: 0 }}>{running ? 'Starting…' : 'Nothing has run yet. Press Analyse to start.'}</p>}
            {log.map((l, i) => <div className="ca-row" key={i}><time>{l.t}</time><span>{l.text}</span></div>)}
            {running && <div className="ca-row ca-live"><time /><span><Spin /> Working…</span></div>}
          </div>
          {running && <p className="small muted" style={{ margin: '10px 0 0' }}>This can take a few minutes. You can leave this page and the work continues on the server.</p>}
        </div>
      </div>

      {status === 'error' && (
        <div className="ca-note bad" role="alert">
          <ShieldAlert className="i" aria-hidden />
          <div><strong>The analysis stopped</strong><p>{p?.error || circ.error || 'Something went wrong.'}</p></div>
          <button className="btn btn-g btn-sm" disabled={analysing} onClick={() => onAnalyse(false)}>Try again</button>
        </div>
      )}
      {status === 'not_applicable' && (
        <div className="ca-note warn">
          <TriangleAlert className="i" aria-hidden />
          <div>
            <strong>The AI judged this circular may not apply to Hexa FinServ</strong>
            <p>{d?.applicability_reason || log.at(-1)?.text}{d?.applicability_confidence != null ? ` (confidence ${d.applicability_confidence.toFixed(2)})` : ''}</p>
          </div>
          <button className="btn btn-o btn-sm" disabled={analysing} onClick={() => onAnalyse(true)}>{analysing && <Spin />}Analyse anyway</button>
        </div>
      )}

      {finished && (
        <div className="ca-result">
          <div className="ca-tiles">
            <div className="ca-tile"><span className="n">{d ? d.obligations : '–'}</span><span className="lbl">Obligations extracted</span></div>
            <div className="ca-tile"><span className="n">{verified ? `${verified[1]}/${verified[2]}` : '–'}</span><span className="lbl">Citations verified</span></div>
            <div className="ca-tile">
              <span className="n">{d ? gapTotal : '–'}</span><span className="lbl">Gaps found</span>
              {d && gapTotal > 0 && <span className="ca-sev">{SEVS.filter((s) => d.gaps[s] > 0).map((s) => <span key={s} className={`chip ${SEV_CLASS[s]}`}>{d.gaps[s]} {SEV_LABEL[s]}</span>)}</span>}
            </div>
            <div className="ca-tile"><span className="n">{d ? d.pending_review : '–'}</span><span className="lbl">Awaiting your review</span></div>
          </div>
          <div className="ca-cta">
            <span className="ai">AI draft · pending compliance officer review</span>
            <span className="row" style={{ gap: 8 }}>
              <Link className="btn btn-g" to="/review">Open Review Queue</Link>
              <Link className="btn btn-p" to={`/circulars/${circ.id}`}>View obligations</Link>
            </span>
          </div>
        </div>
      )}
    </section>
  )
}
