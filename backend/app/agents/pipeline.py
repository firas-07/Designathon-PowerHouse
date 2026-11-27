"""Orchestrator: Ingest (done at upload) -> Applicability -> Extract -> Summary -> Map -> Gap -> Draft.

A plain code-controlled pipeline (deterministic order, auditable). One run at a time. Runs in a background
thread; progress is persisted on the Circular so the UI can poll.
"""
from __future__ import annotations

import logging
import threading

from sqlmodel import Session, delete, select

from app.agents import draft, extract, gap, mapping
from app.agents.common import progress
from app.db import engine
from app.llm.client import get_llm
from app.llm.prompts import load
from app.models.schemas import ApplicabilityOut, SummaryOut
from app.models.tables import (
    ActionItem,
    Circular,
    Clause,
    Gap,
    Mapping,
    Obligation,
    PolicyDraft,
    Setting,
)
from app.services import audit
from app.services.util import jdump

log = logging.getLogger(__name__)
_RUN_LOCK = threading.Lock()  # one pipeline at a time (free LLM quotas, single SQLite writer)
_running: set[str] = set()


def is_running(circular_id: str) -> bool:
    return circular_id in _running


def _applicability(session: Session, circ: Circular) -> bool:
    profile_row = session.get(Setting, "entity_profile")
    profile = profile_row.value if profile_row else ""
    first = session.exec(select(Clause).where(Clause.circular_id == circ.id).order_by(Clause.id).limit(6)).all()
    excerpt = "\n".join(f"[{c.clause_ref}] {c.text[:500]}" for c in first)
    user = (
        f"ENTITY PROFILE:\n{profile}\n\nDOCUMENT: {circ.title} ({circ.regulator}, {circ.reference_no})\n"
        f"EXCERPT:\n{excerpt}\n\nReturn JSON only."
    )
    res = get_llm().structured(stage="applicability", prompt_version="applicability_v1", system=load("applicability_v1"), user=user, schema=ApplicabilityOut)
    circ.applies = res.data.applies
    circ.applicability_reason = res.data.reason.strip()
    circ.applicability_confidence = max(0.0, min(1.0, res.data.confidence))
    session.add(circ)
    audit.record(
        session, actor="agent:applicability", action="checked_applicability", entity_type="circular", entity_id=circ.id, circular_id=circ.id,
        model=res.model, prompt_version="applicability_v1", after={"applies": res.data.applies, "reason": circ.applicability_reason},
        extra={"usage": res.usage},
    )
    session.commit()
    return res.data.applies


def _summary(session: Session, circ: Circular) -> None:
    obs = list(session.exec(select(Obligation).where(Obligation.circular_id == circ.id).order_by(Obligation.id)))
    if not obs:
        return
    lines = "\n".join(f"{o.id} ({o.clause_ref}): {o.plain_summary} [{o.deadline_text}]" for o in obs[:40])
    user = f"DOCUMENT: {circ.title} ({circ.regulator})\nEXTRACTED OBLIGATIONS:\n{lines}\n\nReturn JSON only."
    res = get_llm().structured(stage="summary", prompt_version="summary_v1", system=load("summary_v1"), user=user, schema=SummaryOut)
    valid = {o.id for o in obs}
    circ.plain_summary = res.data.summary.strip()
    circ.summary_clause_ids = jdump([i for i in res.data.relied_on_obligation_ids if i in valid])
    session.add(circ)
    audit.record(
        session, actor="agent:summary", action="wrote_summary", entity_type="circular", entity_id=circ.id, circular_id=circ.id,
        model=res.model, prompt_version="summary_v1", after={"words": len(circ.plain_summary.split())}, extra={"usage": res.usage},
    )
    session.commit()


def reset_ai_outputs(session: Session, circular_id: str) -> None:
    """Remove the previous AI drafts of this circular (only used when re-running). Audit history is never deleted."""
    gids = [g.id for g in session.exec(select(Gap).where(Gap.circular_id == circular_id))]
    oids = [o.id for o in session.exec(select(Obligation).where(Obligation.circular_id == circular_id))]
    if gids:
        session.exec(delete(ActionItem).where(ActionItem.gap_id.in_(gids)))  # type: ignore[attr-defined]
        session.exec(delete(PolicyDraft).where(PolicyDraft.gap_id.in_(gids)))  # type: ignore[attr-defined]
    if oids:
        session.exec(delete(Mapping).where(Mapping.obligation_id.in_(oids)))  # type: ignore[attr-defined]
    session.exec(delete(Gap).where(Gap.circular_id == circular_id))
    session.exec(delete(Obligation).where(Obligation.circular_id == circular_id))
    session.commit()


def run_pipeline(circular_id: str, force: bool = False, actor: str = "user:system") -> None:
    """Entry point for the background thread."""
    if circular_id in _running:
        return
    _running.add(circular_id)
    try:
        with _RUN_LOCK, Session(engine) as session:
            circ = session.get(Circular, circular_id)
            if circ is None:
                return
            try:
                circ.status, circ.error, circ.progress_step, circ.progress_log = "processing", "", 1, "[]"
                session.add(circ)
                session.commit()
                n = len(session.exec(select(Clause).where(Clause.circular_id == circ.id)).all())
                progress(session, circ, f"Ingested {n} clauses from pages {circ.page_start}-{circ.page_end or 'end'}. Text layer OK.", 1)
                reset_ai_outputs(session, circ.id)
                applies = _applicability(session, circ)
                progress(session, circ, ("Applies to Hexa FinServ: " if applies else "May not apply: ") + circ.applicability_reason, 2)
                if not applies and not force:
                    circ.status = "not_applicable"
                    session.add(circ)
                    session.commit()
                    return
                extract.run(session, circ)
                _summary(session, circ)
                mapping.run(session, circ)
                gap.run(session, circ)
                draft.run(session, circ)
                circ.status = "analysed"
                session.add(circ)
                audit.record(
                    session, actor="agent:pipeline", action="pipeline_complete", entity_type="circular", entity_id=circ.id,
                    circular_id=circ.id, after={"status": "analysed"},
                )
                session.commit()
            except Exception as e:
                log.exception("pipeline failed for %s", circular_id)
                session.rollback()
                circ = session.get(Circular, circular_id)
                if circ:
                    circ.status, circ.error = "error", str(e)[:500]
                    session.add(circ)
                    audit.record(
                        session, actor="agent:pipeline", action="pipeline_failed", entity_type="circular", entity_id=circular_id,
                        circular_id=circular_id, after={"error": str(e)[:300]},
                    )
                    session.commit()
    finally:
        _running.discard(circular_id)
