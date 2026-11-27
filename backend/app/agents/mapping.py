"""Stage 4: map each obligation to policy sections and controls (C3).

The whole handbook + control register is sent with every call (it is small), so the model cannot miss a policy
because a search ranked it low. Every target_id the model returns is validated against the real registry.
"""
from __future__ import annotations

from sqlmodel import Session, select

from app.agents.common import progress, run_parallel, usage_total
from app.config import get_settings
from app.llm.client import get_llm
from app.llm.prompts import load
from app.models.schemas import MapOut
from app.models.tables import Circular, Control, Mapping, Obligation, PolicySection
from app.services import audit
from app.services.rules import COVERAGE_RANK
from app.services.util import next_id

PROMPT = "map_v2"


def registry_context(session: Session) -> tuple[str, set[str], set[str]]:
    pols = list(session.exec(select(PolicySection).where(PolicySection.status == "Published").order_by(PolicySection.id)))
    ctls = list(session.exec(select(Control).order_by(Control.control_id)))
    ptxt = "\n".join(
        f'<policy id="{p.id}" policy="{p.policy_name}" heading="{p.heading}" owner="{p.owner}">{p.text}</policy>' for p in pols
    )
    ctxt = "\n".join(
        f'<control id="{c.control_id}" name="{c.control_name}" owner="{c.control_owner}" last_test_result="{c.test_result}" '
        f'frequency="{c.frequency}">{c.description}</control>'
        for c in ctls
    )
    ctx = f"POLICY SECTIONS:\n{ptxt}\n\nCONTROLS:\n{ctxt}"
    return ctx, {p.id for p in pols}, {c.control_id for c in ctls}


def _user(ctx: str, batch: list[Obligation]) -> str:
    obs = "\n".join(
        f'<obligation id="{o.id}" clause="{o.clause_ref}">{o.plain_summary} REQUIRED: {o.action_required} '
        f'TIMING: {o.deadline_text}. QUOTE: "{o.source_quote}"</obligation>'
        for o in batch
    )
    return f"{ctx}\n\nOBLIGATIONS TO MAP:\n{obs}\n\nReturn JSON only."


def effective_coverage(session: Session, obligation_id: str) -> tuple[str, list[Mapping]]:
    """Best POLICY coverage; a control alone can give at most 'partial'."""
    maps = list(session.exec(select(Mapping).where(Mapping.obligation_id == obligation_id)))
    pol = [m.coverage for m in maps if m.target_type == "policy"]
    ctl = [m.coverage for m in maps if m.target_type == "control"]
    if pol:
        best = max(pol, key=lambda c: COVERAGE_RANK[c])
        return best, maps
    if any(c in ("partial", "full") for c in ctl):
        return "partial", maps
    return "none", maps


def run(session: Session, circ: Circular) -> dict:
    s = get_settings()
    obs = list(session.exec(select(Obligation).where(Obligation.circular_id == circ.id).order_by(Obligation.id)))
    ctx, pol_ids, ctl_ids = registry_context(session)
    system = load(PROMPT)
    llm = get_llm()
    size = max(1, s.map_batch_size)
    batches = [obs[i : i + size] for i in range(0, len(obs), size)]

    def call(b: list[Obligation]):
        return llm.structured(stage="map", prompt_version=PROMPT, system=system, user=_user(ctx, b), schema=MapOut)

    results = run_parallel([(lambda b=b: call(b)) for b in batches])
    by_id = {o.id: o for o in obs}
    mapped: set[str] = set()
    n_maps = invalid = failed = 0
    ok_results = []
    missing: list[Obligation] = []
    for batch, res in zip(batches, results, strict=True):
        if isinstance(res, Exception):
            failed += 1
            missing.extend(batch)
            continue
        ok_results.append(res)
        ids = {o.id for o in batch}
        for r in res.data.results:
            if r.obligation_id not in ids or r.obligation_id in mapped:
                continue
            n_maps, invalid = _store(session, by_id[r.obligation_id], r, pol_ids, ctl_ids, res.model, n_maps, invalid)
            mapped.add(r.obligation_id)
        missing.extend(o for o in batch if o.id not in mapped)
    # one retry, one obligation at a time, for anything the batch call skipped
    retry = [o for o in missing if o.id not in mapped]
    if retry:
        for o, res in zip(retry, run_parallel([(lambda o=o: call([o])) for o in retry]), strict=True):
            if isinstance(res, Exception):
                continue
            ok_results.append(res)
            for r in res.data.results:
                if r.obligation_id == o.id and o.id not in mapped:
                    n_maps, invalid = _store(session, o, r, pol_ids, ctl_ids, res.model, n_maps, invalid)
                    mapped.add(o.id)
    audit.record(
        session, actor="agent:map", action="mapped_obligations", entity_type="circular", entity_id=circ.id, circular_id=circ.id,
        model=ok_results[0].model if ok_results else "", prompt_version=PROMPT,
        after={"obligations_mapped": len(mapped), "obligations_total": len(obs), "mappings": n_maps, "invalid_ids_rejected": invalid},
        extra={"usage": usage_total(ok_results), "failed_batches": failed},
    )
    session.commit()
    if obs and not mapped:
        raise RuntimeError("Mapping failed for every obligation (LLM unavailable?)")
    progress(session, circ, f"Mapped {len(mapped)} obligations to {len(pol_ids)} policy sections and {len(ctl_ids)} controls.", 4)
    return {"mapped": len(mapped), "total": len(obs)}


def _store(session, ob, r, pol_ids, ctl_ids, model, n_maps, invalid):
    valid = 0
    for m in r.matches:
        tid = (m.target_id or "").strip()
        if tid in pol_ids:
            ttype = "policy"
        elif tid in ctl_ids:
            ttype = "control"
        else:
            invalid += 1  # hallucinated id: reject (Golden Rule / guardrail B)
            continue
        valid += 1
        conf = round(min(max(0.0, min(1.0, m.confidence)), ob.confidence if ob.confidence else 1.0), 2)
        session.add(
            Mapping(
                id=next_id(session, "MAP"), obligation_id=ob.id, target_type=ttype, target_id=tid, coverage=m.coverage, outdated=bool(m.outdated and ttype == "policy"),
                rationale=m.rationale.strip(), confidence=conf, model=model, prompt_version=PROMPT,
            )
        )
        n_maps += 1
    if valid == 0:  # nothing relevant found anywhere: record an explicit "no coverage" row so the UI can show it
        session.add(
            Mapping(
                id=next_id(session, "MAP"), obligation_id=ob.id, target_type="none", target_id="—", coverage="none",
                rationale=(r.overall_rationale or "No matching policy section or control found.").strip(),
                confidence=round(min(0.9, ob.confidence or 0.9), 2), model=model, prompt_version=PROMPT,
            )
        )
        n_maps += 1
    return n_maps, invalid
