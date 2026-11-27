"""Dict builders for API responses (derived fields: bands, days remaining, citations)."""
from __future__ import annotations

from sqlmodel import Session, select

from app.models.tables import (
    ActionItem,
    AuditEvent,
    Circular,
    Clause,
    Control,
    Evidence,
    Gap,
    Mapping,
    Obligation,
    PolicyDraft,
    PolicySection,
)
from app.services.citations import band
from app.services.rules import rel_days_label
from app.services.util import days_until, jload


def short_name(c: Circular) -> str:
    return c.file_name.rsplit(".", 1)[0].replace("_", " ") if c.file_name else c.title


def conf(c: float) -> dict:
    return {"value": round(c, 2), "band": band(c)}


def cite(c: Circular | None, o: Obligation) -> dict:
    name = short_name(c) if c else ""
    return {
        "circular_id": o.circular_id, "doc": name, "regulator": c.regulator if c else "", "clause_ref": o.clause_ref, "page": o.page,
        "label": f"{name} · {o.clause_ref} · p.{o.page}", "verified": o.citation_verified, "match_score": o.match_score,
    }


def circular_row(session: Session, c: Circular) -> dict:
    obs = session.exec(select(Obligation).where(Obligation.circular_id == c.id)).all()
    gaps = session.exec(select(Gap).where(Gap.circular_id == c.id)).all()
    live_obs = [o for o in obs if o.review_status != "rejected"]
    sev = {"critical": 0, "high": 0, "medium": 0, "low": 0}
    for g in gaps:
        if g.review_status != "rejected":
            sev[g.severity] += 1
    decided = sum(1 for o in live_obs if o.review_status in ("approved", "edited"))
    pending = sum(1 for o in obs if o.review_status == "pending_review")
    if c.status in ("processing", "error", "not_applicable", "new"):
        label = {"processing": "Analysing", "error": "Error", "not_applicable": "Applicability check", "new": "Not analysed"}[c.status]
    elif pending == 0 and obs:
        label = "Reviewed"
    elif decided:
        label = "In review"
    else:
        label = "Awaiting review"
    return {
        "id": c.id, "regulator": c.regulator, "reference_no": c.reference_no, "title": c.title, "short_name": short_name(c),
        "issue_date": c.issue_date, "effective_date": c.effective_date, "source_url": c.source_url, "file_name": c.file_name,
        "page_start": c.page_start, "page_end": c.page_end, "note": c.note, "status": c.status, "status_label": label,
        "applies": c.applies, "applicability_reason": c.applicability_reason, "applicability_confidence": c.applicability_confidence,
        "obligations": len(obs), "approved": decided, "pending_review": pending, "gaps": sev, "error": c.error,
        "progress_step": c.progress_step, "ingested_at": c.ingested_at,
    }


def obligation(session: Session, o: Obligation, circ: Circular | None = None, detail: bool = False) -> dict:
    circ = circ or session.get(Circular, o.circular_id)
    d = {
        "id": o.id, "circular_id": o.circular_id, "circular": short_name(circ) if circ else "", "regulator": circ.regulator if circ else "",
        "clause_id": o.clause_id, "cite": cite(circ, o), "source_quote": o.source_quote, "plain_summary": o.plain_summary,
        "action_required": o.action_required, "applies_to": o.applies_to, "deadline": o.deadline, "deadline_text": o.deadline_text,
        "deadline_rel": rel_days_label(o.deadline), "obligation_type": o.obligation_type, "confidence": conf(o.confidence),
        "confidence_rationale": o.confidence_rationale, "review_status": o.review_status, "review_comment": o.review_comment,
        "model": o.model, "prompt_version": o.prompt_version,
    }
    if detail:
        clause = session.get(Clause, o.clause_id)
        d["clause_text"] = clause.text if clause else ""
        d["mappings"] = [mapping(session, m) for m in session.exec(select(Mapping).where(Mapping.obligation_id == o.id).order_by(Mapping.id))]
        g = session.exec(select(Gap).where(Gap.obligation_id == o.id)).first()
        d["gap"] = gap(session, g, with_children=True) if g else None
    return d


def mapping(session: Session, m: Mapping) -> dict:
    d = {
        "id": m.id, "obligation_id": m.obligation_id, "target_type": m.target_type, "target_id": m.target_id, "coverage": m.coverage, "outdated": m.outdated,
        "rationale": m.rationale, "confidence": conf(m.confidence), "review_status": m.review_status,
    }
    if m.target_type == "policy":
        p = session.get(PolicySection, m.target_id)
        if p:
            d.update(name=p.heading, text=p.text, meta=f"{p.policy_name} · v{p.version} · owner {p.owner}")
    elif m.target_type == "control":
        c = session.get(Control, m.target_id)
        if c:
            d.update(name=c.control_name, text="", meta=f"Owner {c.control_owner} · {c.system} · {c.frequency} · last tested {c.last_tested} · {c.test_result}")
    else:
        d.update(name="No matching policy or control", text="", meta="Nothing in the handbook or control register covers this")
    return d


def gap(session: Session, g: Gap, with_children: bool = False) -> dict:
    o = session.get(Obligation, g.obligation_id)
    circ = session.get(Circular, g.circular_id)
    d = {
        "id": g.id, "obligation_id": g.obligation_id, "circular_id": g.circular_id, "obligation_summary": o.plain_summary if o else "",
        "cite": cite(circ, o) if o else None, "gap_type": g.gap_type, "severity": g.severity, "severity_rationale": g.severity_rationale,
        "reason": g.reason, "policy_ref": g.policy_ref, "owner": g.owner, "owner_email": g.owner_email, "due_date": g.due_date,
        "due_rel": rel_days_label(g.due_date), "overdue": (days_until(g.due_date) or 0) < 0 if g.due_date else False,
        "confidence": conf(g.confidence), "confidence_rationale": g.confidence_rationale, "review_status": g.review_status,
        "review_comment": g.review_comment, "model": g.model, "prompt_version": g.prompt_version,
    }
    acts = session.exec(select(ActionItem).where(ActionItem.gap_id == g.id).order_by(ActionItem.id)).all()
    d["action_ids"] = [a.id for a in acts]
    d["status"] = _gap_status(g, acts)
    if with_children:
        d["actions"] = [action(session, a) for a in acts]
        d["policy_drafts"] = [policy_draft(session, p) for p in session.exec(select(PolicyDraft).where(PolicyDraft.gap_id == g.id))]
    return d


def _gap_status(g: Gap, acts: list[ActionItem]) -> str:
    if g.review_status == "rejected":
        return "Rejected"
    if g.review_status == "pending_review":
        return "Pending review"
    if not acts:
        return "Approved"
    s = acts[0].status
    return {"issued": "Action issued", "in_progress": "In progress", "evidence_submitted": "Evidence submitted", "closed": "Closed", "cancelled": "Cancelled", "draft": "Approved"}.get(s, s)


def action(session: Session, a: ActionItem) -> dict:
    g = session.get(Gap, a.gap_id)
    o = session.get(Obligation, a.obligation_id) if a.obligation_id else None
    circ = session.get(Circular, a.circular_id) if a.circular_id else None
    ev = session.exec(select(Evidence).where(Evidence.action_id == a.id).order_by(Evidence.id)).all()
    pds = session.exec(select(PolicyDraft).where(PolicyDraft.gap_id == a.gap_id)).all() if g else []
    return {
        "id": a.id, "gap_id": a.gap_id, "obligation_id": a.obligation_id, "circular_id": a.circular_id, "title": a.title, "description": a.description,
        "owner": a.owner, "owner_email": a.owner_email, "due_date": a.due_date, "due_rel": rel_days_label(a.due_date),
        "overdue": bool(a.due_date) and (days_until(a.due_date) or 0) < 0 and a.status not in ("closed", "cancelled"),
        "status": a.status, "owner_note": a.owner_note, "verified_by": a.verified_by, "severity": g.severity if g else "", "gap_type": g.gap_type if g else "",
        "gap_review_status": g.review_status if g else "", "cite": cite(circ, o) if o else None, "why": o.plain_summary if o else "",
        "evidence": [{"id": e.id, "filename": e.filename, "size": e.size, "uploaded_by": e.uploaded_by, "uploaded_at": e.uploaded_at} for e in ev],
        "approved_policy_changes": [
            {"id": p.id, "policy_section_id": p.policy_section_id, "proposed_text": p.proposed_text, "review_status": p.review_status}
            for p in pds if p.review_status in ("approved", "edited")
        ],
    }


def policy_draft(session: Session, p: PolicyDraft) -> dict:
    sec = session.get(PolicySection, p.policy_section_id)
    o = session.get(Obligation, p.obligation_id) if p.obligation_id else None
    circ = session.get(Circular, o.circular_id) if o else None
    return {
        "id": p.id, "gap_id": p.gap_id, "obligation_id": p.obligation_id, "policy_section_id": p.policy_section_id,
        "policy_name": sec.policy_name if sec else "", "heading": sec.heading if sec else "", "owner": sec.owner if sec else "",
        "version": sec.version if sec else "", "current_text": p.current_text, "proposed_text": p.proposed_text, "change_summary": p.change_summary,
        "cite": cite(circ, o) if o else None, "confidence": conf(p.confidence), "review_status": p.review_status, "review_comment": p.review_comment,
    }


def audit_row(e: AuditEvent) -> dict:
    return {
        "id": e.id, "ts": e.ts, "actor": e.actor, "actor_name": e.actor_name or e.actor.split(":", 1)[-1],
        "actor_type": "person" if e.actor.startswith("user:") else "agent", "action": e.action, "entity_type": e.entity_type,
        "entity_id": e.entity_id, "circular_id": e.circular_id, "before": jload(e.before, {}), "after": jload(e.after, {}), "comment": e.comment,
        "model": e.model, "prompt_version": e.prompt_version, "extra": jload(e.extra, {}), "hash": e.hash, "prev_hash": e.prev_hash,
    }
