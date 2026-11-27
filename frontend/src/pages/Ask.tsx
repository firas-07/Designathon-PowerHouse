import { useMutation, useQuery } from '@tanstack/react-query'
import { ArrowUp, BookOpen, Check, ChevronDown, Copy, ShieldCheck, Sparkles } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'

import { api } from '../api/client'
import type { AskAnswer, AskSuggestion } from '../api/types'
import { useAuth } from '../auth'
import { PageHeader, Spin } from '../components/ui'
import { fmtDate } from '../lib'

interface Msg { me?: boolean; text: string; a?: AskAnswer }

function SourceCard({ s }: { s: NonNullable<AskAnswer['sources']>[number] }) {
  const [open, setOpen] = useState(false)
  return (
    <div className="ask-src">
      <button type="button" className="ask-src-h" onClick={() => setOpen(!open)} aria-expanded={open}>
        <BookOpen className="i i-sm" aria-hidden />
        <span className="id">{s.id}</span>
        <span className="ask-src-t">{s.name} · {s.heading}</span>
        <span className="small muted">approved {fmtDate(s.approved)}</span>
        <ChevronDown className="i i-sm" aria-hidden style={{ transform: open ? 'rotate(180deg)' : undefined, transition: 'transform .15s' }} />
      </button>
      {open && <p className="ask-src-b">{s.excerpt || 'Open Policy Handbook to read the full section.'}</p>}
    </div>
  )
}

function Chips({ items, onPick, grid }: { items: AskSuggestion[]; onPick: (q: string) => void; grid?: boolean }) {
  return (
    <div className={grid ? 'cp-grid' : 'cp-pills'}>
      {items.map((x) => (
        <button key={x.section_id} type="button" className={grid ? 'cp-card' : 'cp-pill'} onClick={() => onPick(x.question)}>
          {grid && <span className="cp-card-k">{x.policy}</span>}
          <span>{x.question}</span>
        </button>
      ))}
    </div>
  )
}

function CopyBtn({ text }: { text: string }) {
  const [ok, setOk] = useState(false)
  return (
    <button type="button" className="ask-copy" aria-label="Copy answer" title="Copy answer" onClick={() => { void navigator.clipboard?.writeText(text).then(() => { setOk(true); setTimeout(() => setOk(false), 1500) }) }}>
      {ok ? <Check className="i i-sm" aria-hidden /> : <Copy className="i i-sm" aria-hidden />}
    </button>
  )
}

export default function Ask() {
  const { user } = useAuth()
  const [msgs, setMsgs] = useState<Msg[]>([])
  const [draft, setDraft] = useState('')
  const endRef = useRef<HTMLDivElement>(null)
  const taRef = useRef<HTMLTextAreaElement>(null)
  const sugg = useQuery({ queryKey: ['ask-suggestions'], queryFn: () => api.get<AskSuggestion[]>('/api/ask/suggestions') })
  const m = useMutation({
    mutationFn: (q: string) => api.post<AskAnswer>('/api/ask', { question: q }),
    onSuccess: (a) => setMsgs((x) => [...x, { text: a.answer, a }]),
    onError: (e) => setMsgs((x) => [...x, { text: (e as Error).message, a: { answerable: false, answer: (e as Error).message, sources: [], error: true } }]),
  })
  const send = (q: string) => {
    if (!q.trim() || m.isPending) return
    setMsgs((x) => [...x, { me: true, text: q.trim() }])
    setDraft('')
    if (taRef.current) taRef.current.style.height = 'auto'
    m.mutate(q.trim())
  }
  useEffect(() => { endRef.current?.scrollIntoView({ behavior: 'smooth', block: 'end' }) }, [msgs, m.isPending])
  const first = (user?.name ?? '').split(' ')[0]
  const empty = msgs.length === 0
  const noPolicies = sugg.isSuccess && sugg.data.length === 0
  const hasPageHeader = user?.role === 'compliance_officer' || user?.role === 'employee'
  const newChat = !empty && <button className="btn btn-g btn-sm" onClick={() => setMsgs([])}>New chat</button>

  return (
    <>
    {hasPageHeader && <PageHeader title="Ask Hexa Guard">{newChat}</PageHeader>}
    <div className={`cp${hasPageHeader ? ' cp-with-page-header' : ''}`}>
      {!hasPageHeader && <div className="cp-top">
        <span className="cp-brand"><Sparkles className="i i-sm" aria-hidden />Ask Hexa Guard</span>
        {newChat}
      </div>}

      <div className="cp-scroll" aria-live="polite">
        {empty ? (
          <div className="cp-hero">
            <span className="cp-logo"><img src="/Hexaware_favicon.svg" alt="Hexaware" height={30} /></span>
            {hasPageHeader
              ? <h2>{first ? `Hi ${first}, what would you like to check?` : 'What would you like to check?'}</h2>
              : <h1>{first ? `Hi ${first}, what would you like to check?` : 'What would you like to check?'}</h1>}
            <p>I answer only from the company's approved policies, and show the exact section I used. If a topic isn't covered, I'll say so instead of guessing.</p>
            {sugg.isPending ? <span className="muted row" style={{ justifyContent: 'center' }}><Spin />Loading suggestions…</span>
              : noPolicies ? <div className="panel small">No approved policies are loaded yet. Ask your Admin to upload the policy handbook.</div>
                : <Chips items={sugg.data ?? []} onPick={send} grid />}
          </div>
        ) : (
          <div className="cp-thread">
            {msgs.map((x, i) => x.me ? (
              <div key={i} className="cp-me"><div>{x.text}</div></div>
            ) : (
              <div key={i} className="cp-bot">
                <span className="cp-av" aria-hidden><Sparkles className="i i-sm" /></span>
                <div className="cp-bot-b">
                  <span className="cp-name">Hexa Guard</span>
                  <p className={`cp-text ${x.a && !x.a.answerable ? 'none' : ''}`}>{x.text}</p>
                  {x.a && !x.a.answerable && !x.a.error && <span className="small muted">Nothing in the approved policies covers this, so no answer was guessed.</span>}
                  {x.a?.answerable && (
                    <div className="cp-meta"><span className="ask-badge"><ShieldCheck className="i i-sm" aria-hidden />Answered from approved policy</span><CopyBtn text={x.text} /></div>
                  )}
                  {x.a?.answerable && x.a.sources.length > 0 && <div className="ask-srcs"><span className="lbl">Sources</span>{x.a.sources.map((s) => <SourceCard key={s.id} s={s} />)}</div>}
                  {x.a && (x.a.related?.length ?? 0) > 0 && (
                    <div className="ask-rel"><span className="lbl">{x.a.answerable ? 'You might also ask' : 'Related topics we do cover'}</span><Chips items={x.a.related ?? []} onPick={send} /></div>
                  )}
                </div>
              </div>
            ))}
            {m.isPending && (
              <div className="cp-bot"><span className="cp-av" aria-hidden><Sparkles className="i i-sm" /></span>
                <div className="cp-bot-b"><span className="cp-name">Hexa Guard</span><div className="ask-typing" role="status" aria-label="Searching approved policies"><i /><i /><i /><span className="small muted">Searching approved policies…</span></div></div></div>
            )}
            <div ref={endRef} />
          </div>
        )}
      </div>

      <form className="cp-composer" onSubmit={(e) => { e.preventDefault(); send(draft) }}>
        <label htmlFor="q" style={{ display: 'none' }}>Your question</label>
        <textarea id="q" ref={taRef} rows={1} placeholder="Ask about an approved policy…" value={draft} maxLength={500}
          onChange={(e) => { setDraft(e.target.value); e.target.style.height = 'auto'; e.target.style.height = `${Math.min(e.target.scrollHeight, 140)}px` }}
          onKeyDown={(e) => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); send(draft) } }} />
        <button type="submit" className="cp-send" aria-label="Send" disabled={!draft.trim() || m.isPending}>{m.isPending ? <Spin /> : <ArrowUp className="i" aria-hidden />}</button>
      </form>
      <span className="cp-foot">Answers come only from approved company policies · Enter to send, Shift+Enter for a new line</span>
    </div>
    </>
  )
}
