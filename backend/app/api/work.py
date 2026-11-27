"""Obligations, mappings, gaps, action items (tasks), evidence, policy drafts."""
from __future__ import annotations

import re
from pathlib import Path

from fastapi import APIRouter, Depends, File, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel
from sqlmodel import Session, select

from app.api import serializers as S
from app.api.deps import actor, current_user, require
from app.config import get_settings
from app.db import get_session
from app.models.tables import ActionItem, Evidence, Gap, Obligation, PolicyDraft, User
from app.services import audit
from app.services.errors import ApiError
from app.services.util import next_id

router = APIRouter(prefix="/api", tags=["work"])
EVIDENCE_DIR = get_settings().runtime_dir / "evidence"
ALLOWED_EXT = {".pdf", ".docx", ".doc", ".xlsx", ".xls", ".csv", ".txt", ".png", ".jpg", ".jpeg", ".pptx"}
MAX_EVIDENCE_MB = 25
CO = ("compliance_officer", "admin")


@router.get("/obligations")
def obligations(circular: str | None = None, status: str | None = None, session: Session = Depends(get_session), _: User = Depends(require(*CO))):
    q = select(Obligation).order_by(Obligation.id)
    if circular:
        q = q.where(Obligation.circular_id == circular)
    if status:
        q = q.where(Obligation.review_status == status)
    return [S.obligation(session, o) for o in session.exec(q)]


@router.get("/obligations/{oid}")
def obligation_detail(oid: str, session: Session = Depends(get_session), _: User = Depends(require(*CO))):
    o = session.get(Obligation, oid)
    if not o:
        raise ApiError(404, "Obligation not found")
    return S.obligation(session, o, detail=True)


@router.get("/gaps")
def gaps(severity: str | None = None, status: str | None = None, circular: str | None = None, session: Session = Depends(get_session), _: User = Depends(require(*CO))):
    q = select(Gap).order_by(Gap.id)
    if severity:
        q = q.where(Gap.severity == severity)
    if circular:
        q = q.where(Gap.circular_id == circular)
    rows = [S.gap(session, g) for g in session.exec(q)]
    if status:
        rows = [r for r in rows if r["status"] == status]
    order = {"critical": 0, "high": 1, "medium": 2, "low": 3}
    return sorted(rows, key=lambda r: (order[r["severity"]], r["id"]))


@router.get("/gaps/{gid}")
def gap_detail(gid: str, session: Session = Depends(get_session), _: User = Depends(require(*CO))):
    g = session.get(Gap, gid)
    if not g:
        raise ApiError(404, "Gap not found")
    d = S.gap(session, g, with_children=True)
    d["obligation"] = S.obligation(session, session.get(Obligation, g.obligation_id), detail=False)
    return d


@router.get("/actions")
def actions(session: Session = Depends(get_session), _: User = Depends(require(*CO))):
    return [S.action(session, a) for a in session.exec(select(ActionItem).order_by(ActionItem.id))]


def _label(u: User) -> str:
    return f"{u.name} ({u.title})" if u.title else u.name


@router.get("/assignees")
def assignees(session: Session = Depends(get_session), _: User = Depends(require("compliance_officer"))):
    """People an action can be assigned to (everyone except admins)."""
    return [{"id": u.id, "name": u.name, "title": u.title, "role": u.role, "status": u.status, "label": _label(u)}
            for u in session.exec(select(User).where(User.role != "admin").order_by(User.name))]


class Reassign(BaseModel):
    owner_email: str
    comment: str = ""


def _move(session: Session, a: ActionItem, to: User, by: User, comment: str) -> None:
    before = {"owner": a.owner, "owner_email": a.owner_email}
    a.owner, a.owner_email = _label(to), to.id
    session.add(a)
    g = session.get(Gap, a.gap_id)
    if g:
        g.owner, g.owner_email = a.owner, to.id
        session.add(g)
    audit.record(session, action="reassigned_action", entity_type="action", entity_id=a.id, circular_id=a.circular_id,
                 before=before, after={"owner": a.owner, "owner_email": a.owner_email}, comment=comment, **actor(by))


@router.post("/actions/{aid}/reassign")
def reassign(aid: str, body: Reassign, session: Session = Depends(get_session), user: User = Depends(require("compliance_officer"))):
    a = session.get(ActionItem, aid)
    to = session.get(User, body.owner_email.strip().lower())
    if not a:
        raise ApiError(404, "Action not found")
    if not to or to.role == "admin":
        raise ApiError(400, "Pick a person who can own tasks (Employee or Compliance Officer).")
    if a.status in ("closed", "cancelled"):
        raise ApiError(409, "This action is already closed.")
    if a.owner_email != to.id:
        _move(session, a, to, user, body.comment.strip())
        session.commit()
    return S.action(session, a)


class BulkReassign(BaseModel):
    from_email: str
    to_email: str
    comment: str = ""


@router.post("/actions/reassign-bulk")
def reassign_bulk(body: BulkReassign, session: Session = Depends(get_session), user: User = Depends(require("compliance_officer"))):
    """Move every still-open action from one person to another (e.g. placeholder owners -> a real employee)."""
    to = session.get(User, body.to_email.strip().lower())
    if not to or to.role == "admin":
        raise ApiError(400, "Pick a person who can own tasks (Employee or Compliance Officer).")
    rows = [a for a in session.exec(select(ActionItem).where(ActionItem.owner_email == body.from_email.strip().lower())) if a.status not in ("closed", "cancelled") and a.owner_email != to.id]
    for a in rows:
        _move(session, a, to, user, body.comment.strip() or "Bulk reassign")
    session.commit()
    return {"moved": len(rows), "to": _label(to)}


@router.get("/policy-drafts")
def policy_drafts(session: Session = Depends(get_session), _: User = Depends(require(*CO))):
    return [S.policy_draft(session, p) for p in session.exec(select(PolicyDraft).order_by(PolicyDraft.id))]


# ── employee: my tasks ───────────────────────────────────────
@router.get("/my/tasks")
def my_tasks(session: Session = Depends(get_session), user: User = Depends(current_user)):
    rows = [
        S.action(session, a)
        for a in session.exec(select(ActionItem).where(ActionItem.owner_email == user.id).order_by(ActionItem.id))
        if a.status not in ("draft", "cancelled")  # an owner only ever sees work that Compliance approved
    ]
    return rows


def _own_action(session: Session, aid: str, user: User) -> ActionItem:
    a = session.get(ActionItem, aid)
    if not a or a.status in ("draft", "cancelled"):
        raise ApiError(404, "Task not found")
    if user.role == "employee" and a.owner_email != user.id:
        raise ApiError(403, "This task is assigned to someone else.")
    return a


class TaskUpdate(BaseModel):
    status: str | None = None  # issued | in_progress | blocked is not stored: use note
    note: str | None = None


@router.patch("/actions/{aid}")
def update_task(aid: str, body: TaskUpdate, session: Session = Depends(get_session), user: User = Depends(current_user)):
    a = _own_action(session, aid, user)
    if a.status in ("evidence_submitted", "closed"):
        raise ApiError(409, "This task is already submitted or closed.")
    before, after = {}, {}
    if body.status in ("issued", "in_progress") and body.status != a.status:
        before["status"], after["status"] = a.status, body.status
        a.status = body.status
    if body.note is not None and body.note != a.owner_note:
        before["owner_note"], after["owner_note"] = a.owner_note, body.note
        a.owner_note = body.note
    if after:
        session.add(a)
        audit.record(session, action="updated_task", entity_type="action", entity_id=a.id, circular_id=a.circular_id, before=before, after=after, **actor(user))
        session.commit()
    return S.action(session, a)


@router.post("/actions/{aid}/evidence")
async def upload_evidence(aid: str, file: UploadFile = File(...), session: Session = Depends(get_session), user: User = Depends(current_user)):
    a = _own_action(session, aid, user)
    if a.status in ("evidence_submitted", "closed"):
        raise ApiError(409, "Evidence can't be added after submission.")
    name = re.sub(r"[^A-Za-z0-9._ -]", "_", Path(file.filename or "evidence").name)[:120]
    if Path(name).suffix.lower() not in ALLOWED_EXT:
        raise ApiError(400, "Allowed evidence types: PDF, DOCX, XLSX, PPTX, CSV, TXT, PNG, JPG.")
    folder = EVIDENCE_DIR / a.id
    folder.mkdir(parents=True, exist_ok=True)
    dest = folder / name
    n = 1
    while dest.exists():
        dest = folder / f"{Path(name).stem}_{n}{Path(name).suffix}"
        n += 1
    size = 0
    with dest.open("wb") as f:
        while chunk := await file.read(1 << 20):
            size += len(chunk)
            if size > MAX_EVIDENCE_MB << 20:
                f.close()
                dest.unlink(missing_ok=True)
                raise ApiError(413, f"File is larger than {MAX_EVIDENCE_MB} MB.")
            f.write(chunk)
    ev = Evidence(id=next_id(session, "EVD"), action_id=a.id, filename=dest.name, stored_path=str(dest), size=size, uploaded_by=user.name)
    session.add(ev)
    if a.status == "issued":
        a.status = "in_progress"
        session.add(a)
    audit.record(session, action="uploaded_evidence", entity_type="action", entity_id=a.id, circular_id=a.circular_id, after={"file": dest.name, "bytes": size}, **actor(user))
    session.commit()
    return S.action(session, a)


@router.delete("/evidence/{eid}")
def delete_evidence(eid: str, session: Session = Depends(get_session), user: User = Depends(current_user)):
    ev = session.get(Evidence, eid)
    if not ev:
        raise ApiError(404, "Evidence not found")
    a = _own_action(session, ev.action_id, user)
    if a.status in ("evidence_submitted", "closed"):
        raise ApiError(409, "Evidence can't be removed after submission (audit trail).")
    Path(ev.stored_path).unlink(missing_ok=True)
    session.delete(ev)
    audit.record(session, action="removed_evidence", entity_type="action", entity_id=a.id, circular_id=a.circular_id, before={"file": ev.filename}, **actor(user))
    session.commit()
    return S.action(session, a)


@router.get("/evidence/{eid}/download")
def download_evidence(eid: str, session: Session = Depends(get_session)):
    ev = session.get(Evidence, eid)
    if not ev or not Path(ev.stored_path).exists():
        raise ApiError(404, "Evidence not found")
    return FileResponse(ev.stored_path, filename=ev.filename)


@router.post("/actions/{aid}/submit")
def submit_task(aid: str, session: Session = Depends(get_session), user: User = Depends(current_user)):
    a = _own_action(session, aid, user)
    if a.status not in ("issued", "in_progress"):
        raise ApiError(409, "This task can't be submitted in its current state.")
    if not session.exec(select(Evidence).where(Evidence.action_id == a.id)).first():
        raise ApiError(400, "Add at least one evidence file before submitting.")
    before = a.status
    a.status = "evidence_submitted"
    session.add(a)
    audit.record(session, action="submitted_evidence", entity_type="action", entity_id=a.id, circular_id=a.circular_id, before={"status": before}, after={"status": a.status}, **actor(user))
    session.commit()
    return S.action(session, a)


class Decision(BaseModel):
    comment: str = ""


@router.post("/actions/{aid}/verify")
def verify_task(aid: str, body: Decision, session: Session = Depends(get_session), user: User = Depends(require("compliance_officer"))):
    a = session.get(ActionItem, aid)
    if not a or a.status != "evidence_submitted":
        raise ApiError(409, "Only tasks with submitted evidence can be verified.")
    a.status, a.verified_by = "closed", user.name
    session.add(a)
    audit.record(session, action="verified_and_closed", entity_type="action", entity_id=a.id, circular_id=a.circular_id, before={"status": "evidence_submitted"}, after={"status": "closed"}, comment=body.comment, **actor(user))
    session.commit()
    return S.action(session, a)


@router.post("/actions/verify-all")
def verify_all(body: Decision, session: Session = Depends(get_session), user: User = Depends(require("compliance_officer"))):
    """Officer-initiated bulk verification of every action whose evidence has been submitted. One audit event per action."""
    rows = [a for a in session.exec(select(ActionItem).where(ActionItem.status == "evidence_submitted")) if session.exec(select(Evidence).where(Evidence.action_id == a.id)).first()]
    note = body.comment.strip() or "Bulk verified with 'Verify all'"
    for a in rows:
        a.status, a.verified_by = "closed", user.name
        session.add(a)
        audit.record(session, action="verified_and_closed", entity_type="action", entity_id=a.id, circular_id=a.circular_id, before={"status": "evidence_submitted"}, after={"status": "closed"}, comment=note, **actor(user))
    session.commit()
    return {"verified": len(rows)}


@router.post("/actions/{aid}/send-back")
def send_back(aid: str, body: Decision, session: Session = Depends(get_session), user: User = Depends(require("compliance_officer"))):
    a = session.get(ActionItem, aid)
    if not a or a.status != "evidence_submitted":
        raise ApiError(409, "Only tasks with submitted evidence can be sent back.")
    if not body.comment.strip():
        raise ApiError(400, "Say what is missing so the owner can fix it.")
    a.status = "in_progress"
    a.owner_note = f"Sent back by {user.name}: {body.comment.strip()}"
    session.add(a)
    audit.record(session, action="sent_back", entity_type="action", entity_id=a.id, circular_id=a.circular_id, before={"status": "evidence_submitted"}, after={"status": "in_progress"}, comment=body.comment, **actor(user))
    session.commit()
    return S.action(session, a)
