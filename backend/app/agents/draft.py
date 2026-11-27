"""Stage 6: draft the fix (C5): action item for the owner + policy redline. One LLM call per gap.

The owner and due date come from rules (control register), not from the LLM. Everything is pending_review."""
from __future__ import annotations

from sqlmodel import Session, select

from app.agents.common import progress, run_parallel, usage_total
from app.llm.client import get_llm
from app.llm.prompts import load
from app.models.schemas import DraftOut
from app.models.tables import (
    ActionItem,
    Circular,
    Gap,
    Mapping,
    Obligation,
    PolicyDraft,
    PolicySection,
)
from app.services import audit
from app.services.citations import normalise
from app.services.rules import action_due_date, shift_severity
from app.services.util import jdump, next_id

PROMPT = "draft_v1"


def _policy_menu(sections: list[PolicySection]) -> str:
    return "\n".join(f'<policy id="{p.id}" policy="{p.policy_name}" heading="{p.heading}"/>' for p in sections)


def _user(ob: Obligation, gap: Gap, current: list[PolicySection], menu: str) -> str:
    cur = "\n".join(f'<policy id="{p.id}" policy="{p.policy_name}" heading="{p.heading}">{p.text}</policy>' for p in current) or "(none matched)"
    return (
        f'OBLIGATION ({ob.clause_ref}): {ob.plain_summary}\nREQUIRED: {ob.action_required}\nTIMING: {ob.deadline_text}\nQUOTE: "{ob.source_quote}"\n\n'
        f"GAP TYPE: {gap.gap_type}\nRULE-BASED SEVERITY: {gap.severity} ({gap.severity_rationale})\nWHY THE MATCHED POLICY FALLS SHORT: {gap.reason or 'No matching policy or control.'}\n"
        f"OWNER (fixed): {gap.owner}\n\nCURRENT POLICY SECTIONS MATCHED TO THIS OBLIGATION:\n{cur}\n\n"
        f"ALL POLICY SECTIONS (choose policy_section_id only from these ids):\n{menu}\n\nReturn JSON only."
    )


def run(session: Session, circ: Circular) -> dict:
    gaps = list(session.exec(select(Gap).where(Gap.circular_id == circ.id).order_by(Gap.id)))
    sections = list(session.exec(select(PolicySection).where(PolicySection.status == "Published").order_by(PolicySection.id)))
    by_sec = {p.id: p for p in sections}
    menu = _policy_menu(sections)
    system = load(PROMPT)
    llm = get_llm()
    jobs, ctx = [], []
    for g in gaps:
        ob = session.get(Obligation, g.obligation_id)
        matched_ids = [m.target_id for m in session.exec(select(Mapping).where(Mapping.obligation_id == g.obligation_id, Mapping.target_type == "policy"))]
        current = [by_sec[i] for i in matched_ids if i in by_sec][:2]
        ctx.append((g, ob))
        jobs.append(
            lambda ob=ob, g=g, current=current: llm.structured(
                stage="draft", prompt_version=PROMPT, system=system, user=_user(ob, g, current, menu), schema=DraftOut
            )
        )
    results = run_parallel(jobs)
    acts: list[str] = []
    drafts: list[str] = []
    failed = 0
    ok = []
    for (g, ob), res in zip(ctx, results, strict=True):
        if isinstance(res, Exception):
            failed += 1
            _fallback_action(session, g, ob, acts)
            continue
        ok.append(res)
        d = res.data
        if d.severity_adjust and d.severity_rationale.strip():
            g.severity = shift_severity(g.severity, d.severity_adjust)
            g.severity_rationale = d.severity_rationale.strip()
        elif d.severity_rationale.strip():
            g.severity_rationale = f"{g.severity_rationale} {d.severity_rationale.strip()}".strip()
        g.reason = d.gap_reason.strip() or g.reason
        g.confidence = round(min(g.confidence, max(0.0, min(1.0, d.confidence))), 2)
        g.model, g.prompt_version = res.model, f"{g.prompt_version}+{PROMPT}"
        session.add(g)
        aid = next_id(session, "ACT")
        session.add(
            ActionItem(
                id=aid, gap_id=g.id, obligation_id=ob.id, circular_id=circ.id, owner=g.owner, owner_email=g.owner_email,
                title=d.action_title.strip()[:200], description=d.action_description.strip(), due_date=action_due_date(g.due_date),
                status="draft", model=res.model, prompt_version=PROMPT,
            )
        )
        acts.append(aid)
        sec = by_sec.get((d.policy_section_id or "").strip())
        proposed = (d.proposed_text or "").strip()
        if sec and proposed and normalise(proposed) != normalise(sec.text):
            pid = next_id(session, "PU")
            session.add(
                PolicyDraft(
                    id=pid, gap_id=g.id, obligation_id=ob.id, policy_section_id=sec.id, current_text=sec.text, proposed_text=proposed,
                    change_summary=d.change_summary.strip(), citations=jdump([ob.id]), confidence=round(min(g.confidence, d.confidence), 2),
                    model=res.model, prompt_version=PROMPT,
                )
            )
            drafts.append(pid)
    audit.record(
        session, actor="agent:draft", action="drafted_actions", entity_type="circular", entity_id=circ.id, circular_id=circ.id,
        model=ok[0].model if ok else "", prompt_version=PROMPT,
        after={"action_items": len(acts), "policy_drafts": len(drafts), "llm_failures_fallback_used": failed},
        extra={"action_ids": acts, "policy_draft_ids": drafts, "usage": usage_total(ok)},
    )
    session.commit()
    progress(session, circ, f"{len(acts)} action items and {len(drafts)} policy redlines drafted for review.", 6)
    return {"actions": len(acts), "drafts": len(drafts), "failed": failed}


def _fallback_action(session: Session, g: Gap, ob: Obligation, acts: list[str]) -> None:
    """LLM failed for this gap: still create a plain, honest action item from the obligation (no invented text)."""
    aid = next_id(session, "ACT")
    session.add(
        ActionItem(
            id=aid, gap_id=g.id, obligation_id=ob.id, circular_id=g.circular_id, owner=g.owner, owner_email=g.owner_email,
            title=f"Close gap: {ob.action_required}"[:200],
            description=f"Review {ob.clause_ref} and bring policy/controls in line. (Auto-generated without AI drafting because the AI service was unavailable.)",
            due_date=action_due_date(g.due_date), status="draft", prompt_version="fallback",
        )
    )
    acts.append(aid)
