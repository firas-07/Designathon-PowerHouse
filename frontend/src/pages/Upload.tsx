import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Check, FileText, Sparkles, Upload as UpIcon } from 'lucide-react'
import { useRef, useState } from 'react'

import { api } from '../api/client'
import type { CircularRow, Progress } from '../api/types'
import CircularAnalysis from '../components/CircularAnalysis'
import { PageHeader, Spin } from '../components/ui'
import { fmtSize } from '../lib'
import { useToast } from '../toast'

export default function Upload() {
  const qc = useQueryClient()
  const toast = useToast()
  const fileRef = useRef<HTMLInputElement>(null)
  const [cur, setCur] = useState<CircularRow | null>(null)
  const [edits, setEdits] = useState<Partial<Pick<CircularRow, 'regulator' | 'reference_no' | 'issue_date' | 'effective_date' | 'title'>>>({})
  const [drag, setDrag] = useState(false)
  const prog = useQuery({
    queryKey: ['progress', cur?.id], enabled: !!cur && cur.status !== 'new',
    queryFn: () => api.get<Progress>(`/api/circulars/${cur?.id}/progress`),
    refetchInterval: (q) => (q.state.data?.running || q.state.data?.status === 'processing' ? 1500 : false),
  })
  const onErr = (e: unknown) => toast(e instanceof Error ? e.message : 'Failed', 'error')
  const pick = (row: CircularRow) => { setCur(row); setEdits({}) }

  const upload = useMutation({ mutationFn: (f: File) => api.upload<CircularRow>('/api/circulars/upload', f), onSuccess: pick, onError: onErr })
  const analyse = useMutation({
    mutationFn: (force: boolean) => api.post<CircularRow>(`/api/circulars/${cur?.id}/analyse?force=${force}`),
    onSuccess: (r) => { setCur({ ...(cur as CircularRow), status: r.status }); void qc.invalidateQueries({ queryKey: ['progress'] }); void qc.invalidateQueries({ queryKey: ['circulars'] }) }, onError: onErr,
  })
  const save = useMutation({ mutationFn: (body: object) => api.patch<CircularRow>(`/api/circulars/${cur?.id}`, body), onSuccess: (r) => setCur((c) => (c ? { ...c, ...r } : r)), onError: onErr })

  const p = prog.data
  const status = p?.status ?? cur?.status ?? 'new'
  const running = status === 'processing'
  const val = <K extends keyof typeof edits>(k: K, fallback: string) => (edits[k] as string | undefined) ?? fallback
  const fields: { k: 'regulator' | 'reference_no' | 'issue_date' | 'effective_date'; label: string; v: string }[] = cur ? [
    { k: 'regulator', label: 'Regulator', v: cur.regulator }, { k: 'reference_no', label: 'Reference no.', v: cur.reference_no },
    { k: 'issue_date', label: 'Issue date (YYYY-MM-DD)', v: cur.issue_date }, { k: 'effective_date', label: 'Effective date (YYYY-MM-DD)', v: cur.effective_date ?? '' },
  ] : []

  return (
    <div className="col" style={{ gap: 24, maxWidth: 1200 }}>
      <PageHeader title="Upload Compliance Notice" sub="Hexa Guard reads the PDF, checks it applies to Hexa FinServ, and drafts obligations for your review." />
      {!cur && (
        <>
          <section className="card card-b col" style={{ gap: 14 }}>
            <div className="drop" style={drag ? { borderColor: '#3C2CDA' } : undefined}
              onDragOver={(e) => { e.preventDefault(); setDrag(true) }} onDragLeave={() => setDrag(false)}
              onDrop={(e) => { e.preventDefault(); setDrag(false); const f = e.dataTransfer.files[0]; if (f) upload.mutate(f) }}>
              <UpIcon className="i" style={{ width: 36, height: 36, color: '#3C2CDA' }} aria-hidden />
              <span className="mf" style={{ fontSize: 18, fontWeight: 300, color: '#07125E' }}>Drag and drop a circular PDF here</span>
              <span className="small muted">PDF up to 50 MB with a text layer · first 40 pages are analysed · RBI, SEBI, IRDAI, MeitY</span>
              <input ref={fileRef} type="file" accept="application/pdf" hidden onChange={(e) => { const f = e.target.files?.[0]; if (f) upload.mutate(f); e.target.value = '' }} />
              <button className="btn btn-o" type="button" disabled={upload.isPending} onClick={() => fileRef.current?.click()}>{upload.isPending && <Spin />}{upload.isPending ? 'Reading PDF…' : 'Choose PDF'}</button>
            </div>
          </section>
        </>
      )}
      {cur && (
        <section className="card"><div className="card-b col" style={{ gap: 22 }}>
          <div className="ca-file">
            <span className="ca-pdf" aria-hidden><FileText className="i i-lg" /></span>
            <div className="col" style={{ gap: 6, flex: '1 1 240px', minWidth: 0 }}>
              <span className="ca-fname">{cur.file_name}</span>
              <span className="row" style={{ gap: 6 }}>
                {cur.file_size ? <span className="chip st-n">{fmtSize(cur.file_size)}</span> : null}
                <span className="chip st-n">Pages {cur.page_start}–{cur.page_end}{cur.pages_total ? ` of ${cur.pages_total}` : ''}</span>
                <span className="chip st-a"><Check className="i i-sm" aria-hidden />Text layer found</span>
              </span>
            </div>
            {!running && status === 'new' && <button className="btn btn-g btn-sm" onClick={() => setCur(null)}>Choose another</button>}
          </div>
          <div className="ca-sep" />
          <div className="row" style={{ justifyContent: 'space-between' }}>
            <h2 className="ct">Details found in the PDF</h2>
            {cur.suggested?.ai ? <span className="ai"><Sparkles className="i i-sm" aria-hidden />AI-filled · check before analysing</span> : null}
          </div>
          <div className="ca-fields">
            {fields.map((f) => (
              <div className="field" key={f.k}><label htmlFor={`f-${f.k}`}>{f.label}</label>
                <input id={`f-${f.k}`} className="in" value={val(f.k, f.v)} disabled={running || status === 'analysed'} placeholder="Not specified in source"
                  onChange={(e) => setEdits({ ...edits, [f.k]: e.target.value })}
                  onBlur={(e) => { if (e.target.value !== f.v) save.mutate({ [f.k]: e.target.value }) }} />
              </div>
            ))}
          </div>
          {cur.note ? <p className="small muted" style={{ margin: 0 }}>{cur.note}</p> : null}
          {status === 'new' && <div className="row" style={{ justifyContent: 'flex-end' }}><button className="btn btn-p" disabled={analyse.isPending} onClick={() => analyse.mutate(false)}>{analyse.isPending && <Spin />}<Sparkles className="i" aria-hidden />Analyse</button></div>}
        </div></section>
      )}
      {cur && <CircularAnalysis circ={cur} status={status} progress={p} analysing={analyse.isPending} onAnalyse={(force) => analyse.mutate(force)} />}
    </div>
  )
}
