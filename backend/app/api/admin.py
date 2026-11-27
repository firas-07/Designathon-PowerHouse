"""Admin: users and roles, policy library, control register, sources and settings. Every change is audited."""
from __future__ import annotations

import re
from io import BytesIO

from fastapi import APIRouter, Depends, File, Request, UploadFile
from pydantic import BaseModel
from sqlmodel import Session, select

from app.api import serializers as S
from app.api.deps import actor, current_user, require
from app.config import get_settings
from app.db import get_session
from app.models.tables import Control, PolicyDraft, PolicySection, Setting, Source, User, ts
from app.services import audit, directory, seed, sso
from app.services.errors import ApiError
from app.services.seed import SOURCES  # noqa: F401

router = APIRouter(prefix="/api", tags=["admin"])
ROLES = ("admin", "compliance_officer", "employee")


def _user(u: User) -> dict:
    return {"id": u.id, "name": u.name, "role": u.role, "title": u.title, "department": u.department, "status": u.status, "last_active": u.last_active}


@router.get("/users")
def personas(request: Request, session: Session = Depends(get_session)):
    """Public list used by the demo role switcher. With SSO on, it only ever returns the signed-in user."""
    if get_settings().sso_enabled:
        sess = sso.unsign(request.cookies.get(sso.COOKIE))
        u = session.get(User, sess["u"]) if sess else None
        return [_user(u)] if u else []
    return [_user(u) for u in session.exec(select(User).where(User.status == "Active").order_by(User.role, User.name))]


@router.get("/me")
def me(user: User = Depends(current_user)):
    return _user(user)


class Invite(BaseModel):
    email: str
    name: str = ""  # used only when Azure AD gives no display name
    role: str  # required


def check_email(session: Session, raw: str) -> dict:
    """Decide whether this email may be invited. `valid` = may be invited, `verified` = confirmed in Azure AD."""
    email = raw.strip().lower()
    if not directory.EMAIL_RE.match(email) or len(email) > 254:
        return {"state": "invalid_format", "valid": False, "verified": False, "message": "Enter a valid work email address."}
    if session.get(User, email):
        return {"state": "exists", "valid": False, "verified": False, "message": "This user has already been added."}
    r = directory.lookup(email)
    ok = r["state"] == "valid"
    return {**r, "valid": ok or r["state"] == "unavailable", "verified": ok}


@router.get("/admin/users")
def admin_users(session: Session = Depends(get_session), _: User = Depends(require("admin"))):
    return [_user(u) for u in session.exec(select(User).order_by(User.name))]


@router.get("/admin/users/validate")
def validate_email(email: str = "", session: Session = Depends(get_session), _: User = Depends(require("admin"))):
    return check_email(session, email)


@router.post("/admin/users")
def invite(body: Invite, session: Session = Depends(get_session), user: User = Depends(require("admin"))):
    email = body.email.strip().lower()
    if body.role not in ROLES:
        raise ApiError(400, "Role must be admin, compliance_officer or employee.")
    chk = check_email(session, email)
    if not chk["valid"]:
        raise ApiError(409 if chk["state"] == "exists" else 400, chk["message"])
    name = (chk.get("name") or "").strip() if chk["verified"] else ""
    name = name or body.name.strip()  # the Azure AD display name wins; otherwise the admin must type one
    if not name:
        raise ApiError(400, "Name is required.")
    u = User(id=email, name=name, role=body.role, title=chk.get("title", ""), department=chk.get("department", ""), status="Active")
    session.add(u)
    audit.record(session, action="invited_user", entity_type="user", entity_id=email, after={"role": body.role, "azure_ad_verified": chk["verified"]}, **actor(user))
    session.commit()
    return _user(u)


class UserPatch(BaseModel):
    role: str | None = None
    name: str | None = None
    title: str | None = None
    department: str | None = None


@router.patch("/admin/users/{uid}")
def edit_user(uid: str, body: UserPatch, session: Session = Depends(get_session), user: User = Depends(require("admin"))):
    u = session.get(User, uid)
    if not u:
        raise ApiError(404, "User not found")
    if body.role is not None and body.role not in ROLES:
        raise ApiError(400, "Invalid role")
    if body.role is not None and body.role != u.role and u.id == user.id:
        raise ApiError(400, "You can't change your own role.")
    if body.name is not None and not body.name.strip():
        raise ApiError(400, "Name can't be empty.")
    new = {k: (v.strip() if isinstance(v, str) else v) for k, v in body.model_dump(exclude_none=True).items()}
    before = {k: getattr(u, k) for k in new if getattr(u, k) != new[k]}
    if not before:
        return _user(u)
    after = {k: new[k] for k in before}
    for k, v in after.items():
        setattr(u, k, v)
    session.add(u)
    audit.record(session, action="changed_role" if set(after) == {"role"} else "edited_user", entity_type="user", entity_id=u.id, before=before, after=after, **actor(user))
    session.commit()
    return _user(u)


@router.delete("/admin/users/{uid}")
def delete_user(uid: str, session: Session = Depends(get_session), user: User = Depends(require("admin"))):
    u = session.get(User, uid)
    if not u:
        raise ApiError(404, "User not found")
    if u.id == user.id:
        raise ApiError(400, "You can't delete your own account.")
    audit.record(session, action="deleted_user", entity_type="user", entity_id=u.id, before=_user(u), **actor(user))
    session.delete(u)
    session.commit()
    return {"deleted": uid}


@router.get("/policies")
def policies(session: Session = Depends(get_session), _: User = Depends(current_user)):
    """Approved policies in force (read by everyone)."""
    out: dict[str, dict] = {}
    for s in session.exec(select(PolicySection).where(PolicySection.status == "Published").order_by(PolicySection.id)):
        p = out.setdefault(s.policy_id, {"id": s.policy_id, "name": s.policy_name, "owner": s.owner, "version": s.version, "approved": s.approved_date, "sections": []})
        p["sections"].append({"id": s.id, "heading": s.heading, "text": s.text, "owner": s.owner, "version": s.version, "approved": s.approved_date})
        p["version"] = max(p["version"], s.version)
        p["approved"] = max(p["approved"], s.approved_date)
    return list(out.values())


@router.get("/admin/policies")
def policy_library(session: Session = Depends(get_session), _: User = Depends(require("admin", "compliance_officer"))):
    pend = {}
    for d in session.exec(select(PolicyDraft).where(PolicyDraft.review_status == "pending_review")):
        pend.setdefault(d.policy_section_id.split("§")[0], []).append(d.id)
    rows = policies(session, _)  # type: ignore[arg-type]
    for r in rows:
        r["pending_drafts"] = pend.get(r["id"], [])
        r["section_count"] = len(r["sections"])
        r["status"] = "Published"
    return rows


async def _read_text(file: UploadFile, exts: tuple[str, ...]) -> str:
    name = (file.filename or "").lower()
    if not name.endswith(exts):
        raise ApiError(400, f"Upload a {' or '.join(exts)} file.")
    raw = await file.read()
    if len(raw) > 2_000_000:
        raise ApiError(400, "File is larger than 2 MB.")
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError as e:
        raise ApiError(400, "File must be UTF-8 text.") from e


def _extract_policy_document(raw: bytes, name: str) -> str:
    pages: list[list[str]] | None = None
    if name.endswith(".pdf"):
        try:
            import pdfplumber
            with pdfplumber.open(BytesIO(raw)) as pdf:
                pages = [(page.extract_text() or "").strip().splitlines() for page in pdf.pages]
            text = "\n".join("\n".join(p) for p in pages)
        except Exception as e:
            raise ApiError(400, "Unable to read the PDF document.") from e
    else:
        try:
            from docx import Document
            document = Document(BytesIO(raw))
            text = "\n".join(paragraph.text for paragraph in document.paragraphs)
        except Exception as e:
            raise ApiError(400, "Unable to read the DOCX document.") from e

    text = text.strip()
    if not text:
        return ""
    text = seed.normalise_handbook_text(text, pages)  # 'POL-01 Name' -> '## POL-01 Name', drop page footers / contents lines
    if re.search(r"^##\s+POL-\d+\s+", text, re.MULTILINE):
        return text
    return "## POL-01 Uploaded Handbook\n### POL-01§1 Policy Text\n" + text


@router.post("/admin/policies/upload")
async def upload_handbook(file: UploadFile = File(...), session: Session = Depends(get_session), user: User = Depends(require("admin"))):
    """Import a policy handbook from PDF or DOCX."""
    name = (file.filename or "").lower()
    if not name.endswith((".pdf", ".docx")):
        raise ApiError(400, "Upload a .pdf or .docx file.")
    raw = await file.read()
    if len(raw) > 2_000_000:
        raise ApiError(400, "File is larger than 2 MB.")
    text = _extract_policy_document(raw, name)
    if not text.strip():
        raise ApiError(400, "The uploaded document contains no extractable text.")
    try:
        return seed.import_handbook(session, text, actor(user))
    except ValueError as e:
        raise ApiError(400, str(e)) from e


@router.post("/admin/controls/upload")
async def upload_controls(file: UploadFile = File(...), session: Session = Depends(get_session), user: User = Depends(require("admin"))):
    """Control register (.csv)."""
    text = await _read_text(file, (".csv",))
    try:
        return seed.import_controls(session, text, actor(user))
    except ValueError as e:
        raise ApiError(400, str(e)) from e


@router.delete("/admin/policies")
def delete_all_policies(session: Session = Depends(get_session), user: User = Depends(require("admin"))):
    """Remove every policy section from the library. Findings that already cite them keep their own text."""
    secs = list(session.exec(select(PolicySection)))
    if not secs:
        raise ApiError(404, "The policy library is already empty.")
    audit.record(session, action="deleted_all_policies", entity_type="policy", entity_id="handbook",
                 before={"sections": len(secs), "policies": sorted({x.policy_id for x in secs}), "section_ids": sorted(x.id for x in secs)}, **actor(user))
    for x in secs:
        session.delete(x)
    session.commit()
    return {"deleted": len(secs)}


@router.delete("/admin/controls")
def delete_all_controls(session: Session = Depends(get_session), user: User = Depends(require("admin"))):
    """Remove every control from the register."""
    ctls = list(session.exec(select(Control)))
    if not ctls:
        raise ApiError(404, "The control register is already empty.")
    audit.record(session, action="deleted_all_controls", entity_type="control", entity_id="register",
                 before={"controls": len(ctls), "control_ids": sorted(c.control_id for c in ctls)}, **actor(user))
    for c in ctls:
        session.delete(c)
    session.commit()
    return {"deleted": len(ctls)}


@router.get("/admin/controls")
def controls(session: Session = Depends(get_session), _: User = Depends(require("admin", "compliance_officer"))):
    from app.models.tables import Mapping

    linked = {m.target_id for m in session.exec(select(Mapping).where(Mapping.target_type == "control"))}
    return [
        {"control_id": c.control_id, "name": c.control_name, "description": c.description, "owner": c.control_owner, "owner_email": c.owner_email, "system": c.system, "frequency": c.frequency, "last_tested": c.last_tested, "result": c.test_result, "linked_policy": c.linked_policy, "mapped_to_gap": c.control_id in linked}
        for c in session.exec(select(Control).order_by(Control.control_id))
    ]


@router.get("/admin/sources")
def sources(session: Session = Depends(get_session), _: User = Depends(require("admin"))):
    return [{"code": s.code, "name": s.name, "scope": s.scope, "monitoring": s.monitoring, "last_checked": s.last_checked} for s in session.exec(select(Source).order_by(Source.code))]


class SourcePatch(BaseModel):
    monitoring: bool


@router.patch("/admin/sources/{code}")
def toggle_source(code: str, body: SourcePatch, session: Session = Depends(get_session), user: User = Depends(require("admin"))):
    s = session.get(Source, code)
    if not s:
        raise ApiError(404, "Unknown source")
    before = s.monitoring
    s.monitoring = body.monitoring
    session.add(s)
    audit.record(session, action="toggled_source", entity_type="source", entity_id=code, before={"monitoring": before}, after={"monitoring": body.monitoring}, **actor(user))
    session.commit()
    return {"code": s.code, "monitoring": s.monitoring}


def _settings_dict(session: Session) -> dict:
    rows = {r.key: r.value for r in session.exec(select(Setting))}
    cfg = get_settings()
    return {
        "model": cfg.llm_model, "fallback_models": cfg.model_list[1:], "llm_mode": cfg.llm_mode, "keys_configured": len(cfg.api_key_list),
        "confidence_threshold": float(rows.get("confidence_threshold", cfg.confidence_low_threshold)), "review_sla_days": int(rows.get("review_sla_days", cfg.review_sla_days)),
        "block_unverified": rows.get("block_unverified", "true") == "true", "entity_profile": rows.get("entity_profile", ""), "human_approval_always_on": True,
    }


@router.get("/admin/settings")
def get_admin_settings(session: Session = Depends(get_session), _: User = Depends(require("admin"))):
    return _settings_dict(session)


class SettingsPatch(BaseModel):
    confidence_threshold: float | None = None
    review_sla_days: int | None = None
    block_unverified: bool | None = None
    entity_profile: str | None = None


@router.put("/admin/settings")
def put_settings(body: SettingsPatch, session: Session = Depends(get_session), user: User = Depends(require("admin"))):
    before, after = {}, {}
    cur = _settings_dict(session)
    for k, v in body.model_dump(exclude_none=True).items():
        if k == "confidence_threshold" and not 0.1 <= v <= 0.95:
            raise ApiError(400, "Confidence threshold must be between 0.10 and 0.95")
        if k == "review_sla_days" and not 1 <= v <= 30:
            raise ApiError(400, "Review SLA must be 1 to 30 days")
        if k == "entity_profile":
            v = v.strip()
            if len(v) > 4000:
                raise ApiError(400, "Company profile is limited to 4000 characters")
        if cur.get(k) != v:
            before[k], after[k] = cur.get(k), v
            row = session.get(Setting, k) or Setting(key=k)
            row.value = str(v).lower() if isinstance(v, bool) else str(v)
            session.add(row)
    if after:
        audit.record(session, action="changed_settings", entity_type="settings", entity_id="ai", before=before, after=after, **actor(user))
        session.commit()
    return _settings_dict(session)


__all__ = ["router", "S", "ts"]
