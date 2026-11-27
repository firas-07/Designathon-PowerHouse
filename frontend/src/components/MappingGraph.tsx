import { useLayoutEffect, useRef, useState, type ReactNode } from 'react'

import type { Gap, Obligation } from '../api/types'
import { ACTION_LABEL } from '../lib'
import { SevChip } from './ui'

type Edge = { from: string; to: string; tone: 'ok' | 'part' | 'miss' | 'flow' }
type Line = Edge & { d: string }
export type NodeRef = { kind: 'clause' | 'obl' | 'map' | 'gap' | 'act' | 'pol'; id: string }

const TONE: Record<Edge['tone'], { stroke: string; dash?: string }> = {
  ok: { stroke: '#14CBDE' }, part: { stroke: '#EA9D00', dash: '6 4' }, miss: { stroke: '#DA2D2C', dash: '6 4' }, flow: { stroke: '#3C2CDA' },
}
const covTone = (c: string) => (c === 'full' ? 'ok' : c === 'partial' ? 'part' : 'miss')
const covLabel = (c: string, outdated: boolean) => (outdated ? 'Outdated' : c === 'full' ? 'Covered' : c === 'partial' ? 'Partial' : 'Missing')

function Node({ id, cls, sel, onClick, children }: { id: string; cls: string; sel: boolean; onClick: () => void; children: ReactNode }) {
  return <button type="button" data-node={id} className={`mg-node ${cls}${sel ? ' on' : ''}`} onClick={onClick}>{children}</button>
}

/** One graph for the whole page: regulator clause → obligation → matches in our documents → gap → action / policy change.
 *  Every box opens its full details in a side panel. */
export function MappingGraph({ o, gap, selected, onOpen }: { o: Obligation; gap: Gap | null | undefined; selected: string | null; onOpen: (n: NodeRef) => void }) {
  const box = useRef<HTMLDivElement>(null)
  const [lines, setLines] = useState<Line[]>([])
  const [size, setSize] = useState({ w: 0, h: 0 })
  const maps = o.mappings ?? []
  const actions = gap?.actions ?? []
  const drafts = gap?.policy_drafts ?? []

  const edges: Edge[] = [{ from: 'clause', to: 'obl', tone: 'flow' }]
  maps.forEach((m) => {
    const tone = covTone(m.coverage)
    edges.push({ from: 'obl', to: `m-${m.id}`, tone }, { from: `m-${m.id}`, to: gap ? 'gap' : 'nogap', tone })
  })
  if (maps.length === 0) edges.push({ from: 'obl', to: gap ? 'gap' : 'nogap', tone: gap ? 'miss' : 'ok' })
  actions.forEach((a) => edges.push({ from: 'gap', to: `a-${a.id}`, tone: 'flow' }))
  drafts.forEach((d) => edges.push({ from: 'gap', to: `p-${d.id}`, tone: 'flow' }))
  const key = JSON.stringify(edges)

  useLayoutEffect(() => {
    const draw = () => {
      const c = box.current
      if (!c) return
      const cr = c.getBoundingClientRect()
      const out: Line[] = []
      for (const e of edges) {
        const a = c.querySelector(`[data-node="${e.from}"]`)?.getBoundingClientRect()
        const b = c.querySelector(`[data-node="${e.to}"]`)?.getBoundingClientRect()
        if (!a || !b) continue
        const x1 = a.right - cr.left, y1 = a.top + a.height / 2 - cr.top
        const x2 = b.left - cr.left, y2 = b.top + b.height / 2 - cr.top
        const dx = Math.max(24, (x2 - x1) / 2)
        out.push({ ...e, d: `M${x1} ${y1} C${x1 + dx} ${y1}, ${x2 - dx} ${y2}, ${x2} ${y2}` })
      }
      setLines(out)
      setSize({ w: c.offsetWidth, h: c.offsetHeight })
    }
    draw()
    const ro = new ResizeObserver(draw)
    if (box.current) ro.observe(box.current)
    return () => ro.disconnect()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key])

  const is = (k: NodeRef['kind'], id: string) => selected === `${k}:${id}`
  const open = (kind: NodeRef['kind'], id: string) => () => onOpen({ kind, id })

  return (
    <section className="card mg" aria-label="How this requirement connects to our policies, the gap and the action">
      <div className="card-h"><h2 className="ct">How it connects</h2>
        <div className="row small muted mg-legend"><span>Click any box for the full details</span><span><i className="mg-key ok" />Covered</span><span><i className="mg-key part" />Partial</span><span><i className="mg-key miss" />Missing</span></div></div>
      <div className="mg-scroll">
        <div className="mg-canvas" ref={box}>
          <svg className="mg-svg" width={size.w} height={size.h} aria-hidden>
            <defs>{(Object.keys(TONE) as Edge['tone'][]).map((t) => (
              <marker key={t} id={`mg-arrow-${t}`} viewBox="0 0 8 8" refX="7" refY="4" markerWidth="7" markerHeight="7" orient="auto"><path d="M0 0 L8 4 L0 8 z" fill={TONE[t].stroke} /></marker>))}</defs>
            {lines.map((l, i) => <path key={i} d={l.d} fill="none" stroke={TONE[l.tone].stroke} strokeWidth="2" strokeDasharray={TONE[l.tone].dash} markerEnd={`url(#mg-arrow-${l.tone})`} />)}
          </svg>

          <div className="mg-col"><span className="mg-h">1 · Regulator says</span><div className="mg-stack">
            <Node id="clause" cls="clause" sel={is('clause', 'clause')} onClick={open('clause', 'clause')}>
              <span className="mg-k">{o.cite.clause_ref} · p.{o.cite.page}</span>
              <span className="mg-t clamp4">“{o.source_quote}”</span>
              <span className={`mg-b ${o.cite.verified ? 'ok' : 'miss'}`}>{o.cite.verified ? 'Citation verified' : 'Unverified citation'}</span>
            </Node></div></div>

          <div className="mg-col"><span className="mg-h">2 · Obligation</span><div className="mg-stack">
            <Node id="obl" cls="obl" sel={is('obl', 'obl')} onClick={open('obl', 'obl')}>
              <span className="mg-k">{o.id} · {o.review_status.replace('_', ' ')}</span>
              <span className="mg-t clamp4">{o.plain_summary}</span>
              <span className="mg-b">{o.confidence.band} {o.confidence.value.toFixed(2)}</span>
            </Node></div></div>

          <div className="mg-col"><span className="mg-h">3 · Our policies and controls</span><div className="mg-stack">
            {maps.length === 0 && <div className="mg-node miss static"><span className="mg-k">No match</span><span className="mg-t">Nothing found</span></div>}
            {maps.map((m) => (
              <Node key={m.id} id={`m-${m.id}`} cls={covTone(m.coverage)} sel={is('map', m.id)} onClick={open('map', m.id)}>
                <span className="mg-k">{m.target_type === 'none' ? 'Gap' : m.target_type === 'policy' ? 'Policy' : 'Control'}{m.target_id && m.target_type !== 'none' ? ` · ${m.target_id}` : ''}</span>
                <span className="mg-t clamp3">{m.target_type === 'none' ? 'No matching policy or control' : (m.name ?? m.target_id)}</span>
                <span className={`mg-b ${covTone(m.coverage)}`}>{covLabel(m.coverage, m.outdated)}</span>
              </Node>))}</div></div>

          <div className="mg-col"><span className="mg-h">4 · Result</span><div className="mg-stack">
            {gap ? (
              <Node id="gap" cls="gap" sel={is('gap', gap.id)} onClick={open('gap', gap.id)}>
                <span className="mg-k">{gap.id} · {gap.gap_type}</span>
                <span className="mg-t clamp4">{gap.reason}</span>
                <span className="row" style={{ gap: 6 }}><SevChip sev={gap.severity} /></span>
              </Node>
            ) : (
              <div className="mg-node ok static" data-node="nogap"><span className="mg-k">No gap</span><span className="mg-t">Our policies already cover this</span></div>
            )}</div></div>

          <div className="mg-col"><span className="mg-h">5 · What happens next</span><div className="mg-stack">
            {gap && actions.length === 0 && drafts.length === 0 && <div className="mg-node muted static"><span className="mg-t">No action drafted yet</span></div>}
            {actions.map((a) => (
              <Node key={a.id} id={`a-${a.id}`} cls="act" sel={is('act', a.id)} onClick={open('act', a.id)}>
                <span className="mg-k">Action · {a.id}</span>
                <span className="mg-t clamp3">{a.title}</span>
                <span className="mg-b">{ACTION_LABEL[a.status]} · {a.owner.split(' (')[0]}</span>
              </Node>))}
            {drafts.map((d) => (
              <Node key={d.id} id={`p-${d.id}`} cls="pol" sel={is('pol', d.id)} onClick={open('pol', d.id)}>
                <span className="mg-k">Policy change · {d.id}</span>
                <span className="mg-t clamp3">{d.policy_section_id}{d.heading ? ` · ${d.heading}` : ''}</span>
                <span className="mg-b">{d.review_status.replace('_', ' ')}</span>
              </Node>))}</div></div>
        </div>
      </div>
    </section>
  )
}
