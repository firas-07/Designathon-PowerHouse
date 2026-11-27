"""The ONLY way to write audit events (Golden Rule 5).

Append-only and hash-chained: hash = sha256(prev_hash + canonical_json(event)).
There is deliberately no update/delete function for AuditEvent in this codebase.

Concurrency: the chain must be strictly ordered, so `record()` takes a process-wide lock on the
first call inside a transaction and releases it when that transaction ends (commit/rollback/close).
"""
from __future__ import annotations

import hashlib
import json
import threading
from typing import Any

from sqlalchemy import event
from sqlmodel import Session, select

from app.models.tables import AuditEvent, ts
from app.services.util import jdump

_LOCK = threading.RLock()
_FIELDS = ("ts", "actor", "actor_name", "action", "entity_type", "entity_id", "circular_id", "before", "after", "comment", "model", "prompt_version", "extra")


@event.listens_for(Session, "after_transaction_end")
def _release_audit_lock(session: Session, transaction) -> None:
    if transaction.parent is None and session.info.pop("audit_locked", False):
        _LOCK.release()


def _canonical(ev: AuditEvent) -> str:
    return json.dumps({f: getattr(ev, f) for f in _FIELDS}, sort_keys=True, ensure_ascii=False)


def compute_hash(prev_hash: str, ev: AuditEvent) -> str:
    return hashlib.sha256((prev_hash + _canonical(ev)).encode()).hexdigest()


def record(
    session: Session,
    *,
    actor: str,
    action: str,
    entity_type: str = "",
    entity_id: str = "",
    circular_id: str = "",
    before: Any = None,
    after: Any = None,
    comment: str = "",
    model: str = "",
    prompt_version: str = "",
    extra: Any = None,
    actor_name: str = "",
) -> AuditEvent:
    if not session.info.get("audit_locked"):
        _LOCK.acquire()
        session.info["audit_locked"] = True
    last = session.exec(select(AuditEvent).order_by(AuditEvent.id.desc()).limit(1)).first()  # type: ignore[union-attr]
    ev = AuditEvent(
        ts=ts(),
        actor=actor,
        actor_name=actor_name,
        action=action,
        entity_type=entity_type,
        entity_id=entity_id,
        circular_id=circular_id,
        before=jdump(before if before is not None else {}),
        after=jdump(after if after is not None else {}),
        comment=comment,
        model=model,
        prompt_version=prompt_version,
        extra=jdump(extra if extra is not None else {}),
        prev_hash=last.hash if last else "",
    )
    ev.hash = compute_hash(ev.prev_hash, ev)
    session.add(ev)
    session.flush()
    return ev


def verify_chain(session: Session) -> dict:
    """Recompute the whole chain. Returns {ok, checked, first_broken_id|None}."""
    prev = ""
    n = 0
    for ev in session.exec(select(AuditEvent).order_by(AuditEvent.id)):  # type: ignore[arg-type]
        n += 1
        if ev.prev_hash != prev or ev.hash != compute_hash(prev, ev):
            return {"ok": False, "checked": n, "first_broken_id": ev.id}
        prev = ev.hash
    return {"ok": True, "checked": n, "first_broken_id": None}
