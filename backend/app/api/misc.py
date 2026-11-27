"""Health, dashboard, audit trail, Ask Hexa Guard."""
from __future__ import annotations

from datetime import timedelta

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlmodel import Session, select

from app.agents import qa
from app.api import serializers as S
from app.api.deps import current_user, require
from app.config import get_settings
from app.db import get_session
from app.llm.client import LLMError, get_llm
from app.models.tables import ActionItem, AuditEvent, Circular, Gap, Obligation, PolicyDraft, User
from app.services import audit
from app.services.rules import rel_days_label
from app.services.util import days_until, today

router = APIRouter(prefix="/api", tags=["misc"])


@router.get("/health")
def health() -> dict:
    s = get_settings()
    return {"status": "ok", "env": s.app_env, "llm_model": s.llm_model, "llm_mode": s.llm_mode, "keys_configured": len(s.api_key_list)}


@router.get("/health/llm")
def health_llm() -> dict:
    try:
        return {"status": "ok", **get_llm().ping()}
    except LLMError as e:
        return {"status": "error", "detail": str(e)}


@router.get("/dashboard")
def dashboard(session: Session = Depends(get_session), _: User = Depends(require("compliance_officer", "admin"))):
    circs = session.exec(select(Circular).order_by(Circular.id)).all()
    obs = session.exec(select(Obligation)).all()
    gaps = session.exec(select(Gap)).all()
    acts = {a.gap_id: a for a in session.exec(select(ActionItem))}
    drafts = session.exec(select(PolicyDraft)).all()
    live_gaps = [g for g in gaps if g.review_status != "rejected"]
    open_gaps = [g for g in live_gaps if not (acts.get(g.id) and acts[g.id].status == "closed")]
    open_obl = {g.obligation_id for g in open_gaps}
    pending = [o for o in obs if o.review_status == "pending_review"] + [g for g in gaps if g.review_status == "pending_review"] + [d for d in drafts if d.review_status == "pending_review"]
    low = [x for x in pending if x.confidence < get_settings().confidence_low_threshold]
    sev = {"critical": 0, "high": 0, "medium": 0, "low": 0}
    for g in open_gaps:
        sev[g.severity] += 1
    overdue = [a for a in acts.values() if a.due_date and (days_until(a.due_date) or 0) < 0 and a.status not in ("closed", "cancelled", "draft")]
    horizon = today() + timedelta(days=30)
    due = []
    for a in acts.values():
        if a.status in ("closed", "cancelled", "draft") or not a.due_date:
            continue
        g = next((x for x in gaps if x.id == a.gap_id), None)
        if (days_until(a.due_date) or 0) <= (horizon - today()).days:
            due.append({"id": a.id, "title": a.title, "owner": a.owner, "severity": g.severity if g else "", "due_date": a.due_date, "rel": rel_days_label(a.due_date), "overdue": (days_until(a.due_date) or 0) < 0})
    due.sort(key=lambda d: d["due_date"])
    return {
        "as_of": today().isoformat(), "open_obligations": len(open_obl), "total_obligations": len(obs), "pending_review": len(pending), "low_confidence_pending": len(low),
        "critical_open": sev["critical"], "overdue_actions": len(overdue), "overdue_first": overdue[0].id if overdue else None, "gaps_by_severity": sev, "open_gaps": len(open_gaps),
        "circulars": [S.circular_row(session, c) for c in circs], "due_soon": due[:8],
    }


@router.get("/audit")
def audit_list(actor_type: str | None = None, user: str | None = None, circular: str | None = None, entity: str | None = None, days: int | None = None, limit: int = 300,
               session: Session = Depends(get_session), _: User = Depends(require("compliance_officer", "admin"))):
    q = select(AuditEvent).order_by(AuditEvent.id.desc())  # type: ignore[union-attr]
    if circular:
        q = q.where(AuditEvent.circular_id == circular)
    if entity:
        q = q.where(AuditEvent.entity_id == entity)
    rows = [S.audit_row(e) for e in session.exec(q.limit(max(1, min(limit, 1000))))]
    if actor_type in ("person", "agent"):
        rows = [r for r in rows if r["actor_type"] == actor_type]
    if user:
        rows = [r for r in rows if r["actor"] == f"user:{user}"]
    if days:
        cutoff = (today() - timedelta(days=days)).isoformat()
        rows = [r for r in rows if r["ts"][:10] >= cutoff]
    return {"count": len(rows), "events": rows}


@router.get("/audit/verify")
def audit_verify(session: Session = Depends(get_session), _: User = Depends(require("compliance_officer", "admin"))):
    return audit.verify_chain(session)


class Question(BaseModel):
    question: str


@router.get("/ask/suggestions")
def ask_suggestions(session: Session = Depends(get_session), _: User = Depends(current_user)):
    return qa.suggestions(session)


@router.post("/ask")
def ask(body: Question, session: Session = Depends(get_session), user: User = Depends(current_user)):
    q = body.question.strip()
    if len(q) < 3:
        return {"answerable": False, "answer": "Please type a question.", "sources": []}
    return qa.ask(session, q[:500], user.id, user.name)
