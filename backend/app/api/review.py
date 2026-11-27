"""Compliance-officer review queue and decisions (M4)."""
from __future__ import annotations

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlmodel import Session, select

from app.api import serializers as S
from app.api.deps import require
from app.db import get_session
from app.models.tables import ActionItem, Gap, Obligation, PolicyDraft, User
from app.services import review as R

router = APIRouter(prefix="/api", tags=["review"])


@router.get("/review/queue")
def queue(session: Session = Depends(get_session), _: User = Depends(require("compliance_officer"))):
    items: list[dict] = []
    for o in session.exec(select(Obligation).where(Obligation.review_status == "pending_review")):
        d = S.obligation(session, o, detail=True)
        items.append({"kind": "obligation", "id": o.id, "title": o.plain_summary, "source": d["regulator"], "confidence": d["confidence"], "unverified": not o.citation_verified, "data": d})
    for g in session.exec(select(Gap).where(Gap.review_status == "pending_review")):
        o = session.get(Obligation, g.obligation_id)
        if o and o.review_status == "rejected":
            continue
        d = S.gap(session, g, with_children=True)
        d["obligation"] = S.obligation(session, o, detail=True) if o else None
        items.append({"kind": "gap", "id": g.id, "title": (o.plain_summary if o else g.reason), "source": d["cite"]["regulator"] if d.get("cite") else "", "confidence": d["confidence"], "unverified": bool(o and not o.citation_verified), "data": d})
    for p in session.exec(select(PolicyDraft).where(PolicyDraft.review_status == "pending_review")):
        d = S.policy_draft(session, p)
        items.append({"kind": "policy_draft", "id": p.id, "title": f"{d['policy_section_id']} · {d['heading']}", "source": d["cite"]["regulator"] if d.get("cite") else "", "confidence": d["confidence"], "unverified": False, "data": d})
    items.sort(key=lambda i: (i["confidence"]["value"], i["id"]))  # lowest confidence first
    return {"count": len(items), "items": items}


class ReviewBody(BaseModel):
    entity_type: str
    entity_id: str
    decision: str
    comment: str = ""
    edits: dict | None = None


@router.post("/reviews")
def decide(body: ReviewBody, session: Session = Depends(get_session), user: User = Depends(require("compliance_officer"))):
    return R.apply_review(session, user, body.entity_type, body.entity_id, body.decision, body.comment, body.edits)


class BulkBody(BaseModel):
    comment: str = ""


@router.get("/review/bulk-preview")
def bulk_preview(session: Session = Depends(get_session), _: User = Depends(require("compliance_officer"))):
    """What 'Approve all' would do right now, so the UI can show exact numbers before the officer confirms."""
    return _bulk_plan(session)


def _bulk_plan(session: Session) -> dict:
    obls = list(session.exec(select(Obligation).where(Obligation.review_status == "pending_review")))
    ok_obl = [o for o in obls if o.citation_verified]
    bad_obl = {o.id for o in obls if not o.citation_verified}
    gaps = list(session.exec(select(Gap).where(Gap.review_status == "pending_review")))
    rejected = {o.id for o in session.exec(select(Obligation).where(Obligation.review_status == "rejected"))}
    ok_gap = [g for g in gaps if g.obligation_id not in bad_obl and g.obligation_id not in rejected]
    drafts = list(session.exec(select(PolicyDraft).where(PolicyDraft.review_status == "pending_review")))
    ok_gap_ids = {g.id for g in ok_gap}
    blocked_gap_ids = {g.id for g in gaps} - ok_gap_ids
    ok_drafts = [d for d in drafts if d.gap_id not in blocked_gap_ids]
    ok_drafts.sort(key=lambda d: (d.confidence, d.id))  # lowest confidence first, so the most confident wording is applied last and stays in force
    per_section: dict[str, int] = {}
    for d in ok_drafts:
        per_section[d.policy_section_id] = per_section.get(d.policy_section_id, 0) + 1
    return {
        "obligations": [o.id for o in ok_obl], "gaps": [g.id for g in ok_gap], "policy_changes": [d.id for d in ok_drafts],
        "sections_changed": len(per_section), "overlapping_sections": sum(1 for n in per_section.values() if n > 1),
        "skipped_unverified": len(obls) - len(ok_obl) + sum(1 for g in gaps if g.obligation_id in bad_obl),
    }


@router.post("/reviews/approve-all")
def approve_all(body: BulkBody, session: Session = Depends(get_session), user: User = Depends(require("compliance_officer"))):
    """Officer-initiated bulk approval. Every item still gets its own Review row and audit event (through apply_review).
    NOT included: unverified citations (Golden Rule 2) and anything that depends on them. Policy changes are included: each
    approval publishes a new version of its section (visible in the audit trail), so when several changes target the same
    section the last one applied (highest confidence) is the text in force."""
    plan = _bulk_plan(session)
    note = (body.comment.strip() or "Bulk approved with 'Approve all'")[:300]
    done = {"obligation": 0, "gap": 0, "policy_draft": 0}
    failed: list[str] = []
    issued_before = session.exec(select(ActionItem).where(ActionItem.status == "issued")).all()
    for kind, ids in (("obligation", plan["obligations"]), ("gap", plan["gaps"]), ("policy_draft", plan["policy_changes"])):
        for eid in ids:
            try:
                R.apply_review(session, user, kind, eid, "approve", note)
                done[kind] += 1
            except Exception as e:  # one bad item must never stop or hide the others
                session.rollback()
                failed.append(f"{eid}: {getattr(e, 'message', str(e))}")
    issued_after = session.exec(select(ActionItem).where(ActionItem.status == "issued")).all()
    return {
        "approved_obligations": done["obligation"], "approved_gaps": done["gap"], "approved_policy_changes": done["policy_draft"], "actions_issued": max(0, len(issued_after) - len(issued_before)),
        "skipped_unverified": plan["skipped_unverified"], "sections_changed": plan["sections_changed"], "failed": failed[:10],
    }


@router.get("/reviews")
def history(entity_id: str | None = None, session: Session = Depends(get_session), _: User = Depends(require("compliance_officer", "admin"))):
    from app.models.tables import Review
    from app.services.util import jload

    q = select(Review).order_by(Review.id.desc())  # type: ignore[attr-defined]
    if entity_id:
        q = q.where(Review.entity_id == entity_id)
    return [{"id": r.id, "entity_type": r.entity_type, "entity_id": r.entity_id, "decision": r.decision, "reviewer": r.reviewer, "comment": r.comment, "before": jload(r.before, {}), "after": jload(r.after, {}), "ts": r.ts} for r in session.exec(q.limit(200))]


__all__ = ["router", "ActionItem"]
