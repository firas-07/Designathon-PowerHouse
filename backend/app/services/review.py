"""Human review decisions (Golden Rules 3 and 4). The ONLY code that may set review_status to
approved / edited / rejected is apply_review() - agents never do (a test enforces this).

Cascades (all audited):
- gap approve/edit  -> its draft action items become 'issued' (automatic step, actor system:review)
- gap reject        -> its action items are cancelled, pending policy drafts rejected
- obligation reject -> its gaps rejected, actions cancelled, pending drafts rejected
- policy_draft approve/edit -> the policy section is updated and re-published with a bumped version
"""
from __future__ import annotations

from sqlmodel import Session, select

from app.models.tables import (
    ActionItem,
    Circular,
    Clause,
    Gap,
    Obligation,
    PolicyDraft,
    PolicySection,
    Review,
    Setting,
    User,
    ts,
)
from app.services import audit
from app.services.citations import verify
from app.services.errors import ApiError
from app.services.rules import SEVERITIES
from app.services.util import iso, jdump, next_id, parse_date, today

MODELS = {"obligation": Obligation, "gap": Gap, "policy_draft": PolicyDraft}
EDITABLE = {
    "obligation": {"plain_summary", "action_required", "applies_to", "deadline_text", "deadline", "source_quote"},
    "gap": {"severity", "owner_email", "due_date", "policy_ref", "reason"},
    "policy_draft": {"proposed_text"},
}
STATUS = {"approve": "approved", "edit": "edited", "reject": "rejected"}


def _setting_bool(session: Session, key: str, default: bool = True) -> bool:
    row = session.get(Setting, key)
    return (row.value.lower() == "true") if row else default


def _bump(version: str) -> str:
    try:
        major, minor = (version.split(".") + ["0"])[:2]
        return f"{int(major)}.{int(minor) + 1}"
    except ValueError:
        return version


def apply_review(
    session: Session, user: User, entity_type: str, entity_id: str, decision: str, comment: str = "", edits: dict | None = None
) -> dict:
    if entity_type not in MODELS:
        raise ApiError(400, f"Unknown entity type: {entity_type}")
    if decision not in STATUS:
        raise ApiError(400, "Decision must be approve, edit or reject")
    ent = session.get(MODELS[entity_type], entity_id)
    if ent is None:
        raise ApiError(404, f"{entity_id} not found")
    if ent.review_status != "pending_review":
        raise ApiError(409, f"{entity_id} was already reviewed ({ent.review_status}).")
    comment = (comment or "").strip()
    if decision in ("edit", "reject") and not comment:
        raise ApiError(400, "A comment is required to edit or reject a finding.")

    effects: list[str] = []
    before: dict = {"review_status": ent.review_status}
    after: dict = {}
    circ_id = getattr(ent, "circular_id", "") or ""

    if decision == "approve" and entity_type == "obligation" and not ent.citation_verified and _setting_bool(session, "block_unverified"):
        raise ApiError(409, "This citation could not be verified against the PDF. Edit the quote to match the source, or reject the finding.")

    if decision == "edit":
        edits = {k: v for k, v in (edits or {}).items() if k in EDITABLE[entity_type] and v is not None}
        changed = {k: v for k, v in edits.items() if str(getattr(ent, k, "")) != str(v)}
        if not changed:
            raise ApiError(400, "Edit selected but nothing was changed.")
        for k, v in changed.items():
            before[k] = getattr(ent, k)
            _set_field(session, ent, entity_type, k, v)
            after[k] = getattr(ent, k)
    ent.review_status = STATUS[decision]
    ent.review_comment = comment
    after["review_status"] = ent.review_status
    session.add(ent)
    session.flush()

    rid = next_id(session, "REV")
    session.add(Review(id=rid, entity_type=entity_type, entity_id=entity_id, decision=decision, reviewer=user.id, comment=comment, before=jdump(before), after=jdump(after), ts=ts()))
    audit.record(
        session, actor=f"user:{user.id}", actor_name=user.name, action=f"review_{decision}", entity_type=entity_type, entity_id=entity_id,
        circular_id=circ_id, before=before, after=after, comment=comment, extra={"review_id": rid},
    )

    if entity_type == "gap":
        effects += _cascade_gap(session, ent, decision, rid, comment, owner_changed="owner_email" in after)
    elif entity_type == "obligation" and decision == "reject":
        for g in session.exec(select(Gap).where(Gap.obligation_id == ent.id)):
            if g.review_status != "rejected":
                g.review_status, g.review_comment = "rejected", f"Obligation {ent.id} was rejected: {comment}"
                session.add(g)
                audit.record(session, actor="system:review", actor_name="Automatic (cascade)", action="review_reject", entity_type="gap", entity_id=g.id, circular_id=g.circular_id, before={"review_status": "pending_review"}, after={"review_status": "rejected"}, comment=g.review_comment, extra={"trigger": rid})
                effects += _cascade_gap(session, g, "reject", rid, comment, False)
    elif entity_type == "policy_draft" and decision in ("approve", "edit"):
        effects.append(_publish_policy(session, ent, user, rid))
    session.commit()
    return {"review_id": rid, "entity_id": entity_id, "review_status": ent.review_status, "effects": effects}


def _set_field(session: Session, ent, entity_type: str, key: str, value) -> None:
    if entity_type == "gap":
        if key == "severity":
            if value not in SEVERITIES:
                raise ApiError(400, "Severity must be critical, high, medium or low")
        elif key == "owner_email":
            u = session.get(User, value)
            if not u:
                raise ApiError(400, f"Unknown owner: {value}")
            ent.owner, ent.owner_email = f"{u.name} ({u.title})", u.id
            return
        elif key == "due_date":
            d = parse_date(str(value))
            if not d:
                raise ApiError(400, "Due date must be a valid date (YYYY-MM-DD)")
            value = iso(d)
    elif entity_type == "obligation":
        if key == "deadline":
            d = parse_date(str(value))
            if str(value).strip() and not d:
                raise ApiError(400, "Deadline must be a valid date (YYYY-MM-DD)")
            value = iso(d)
        elif key == "source_quote":
            clause = session.get(Clause, ent.clause_id)
            ok, score = verify(str(value), clause.text if clause else "")
            if not ok:
                raise ApiError(400, "That quote is not found in the source clause. Copy the wording exactly from the PDF.")
            ent.citation_verified, ent.match_score = True, score
    setattr(ent, key, value)


def _cascade_gap(session: Session, g: Gap, decision: str, rid: str, comment: str, owner_changed: bool) -> list[str]:
    out: list[str] = []
    actions = list(session.exec(select(ActionItem).where(ActionItem.gap_id == g.id)))
    if decision in ("approve", "edit"):
        for a in actions:
            if owner_changed:
                a.owner, a.owner_email = g.owner, g.owner_email
            if a.status == "draft":
                a.status = "issued"
                session.add(a)
                audit.record(
                    session, actor="system:review", actor_name="Automatic (on approval)", action="issued_action", entity_type="action", entity_id=a.id,
                    circular_id=g.circular_id, before={"status": "draft"}, after={"status": "issued", "owner": a.owner}, extra={"trigger": rid, "gap": g.id},
                )
                out.append(f"{a.id} issued to {a.owner}")
            else:
                session.add(a)
    else:
        for a in actions:
            if a.status not in ("closed", "cancelled"):
                prev = a.status
                a.status = "cancelled"
                session.add(a)
                audit.record(session, actor="system:review", actor_name="Automatic (cascade)", action="cancelled_action", entity_type="action", entity_id=a.id, circular_id=g.circular_id, before={"status": prev}, after={"status": "cancelled"}, extra={"trigger": rid})
                out.append(f"{a.id} cancelled")
        for p in session.exec(select(PolicyDraft).where(PolicyDraft.gap_id == g.id, PolicyDraft.review_status == "pending_review")):
            p.review_status, p.review_comment = "rejected", f"Gap {g.id} was rejected: {comment}"
            session.add(p)
            audit.record(session, actor="system:review", actor_name="Automatic (cascade)", action="review_reject", entity_type="policy_draft", entity_id=p.id, circular_id=g.circular_id, before={"review_status": "pending_review"}, after={"review_status": "rejected"}, extra={"trigger": rid})
            out.append(f"{p.id} rejected")
    return out


def _publish_policy(session: Session, draft: PolicyDraft, user: User, rid: str) -> str:
    sec = session.get(PolicySection, draft.policy_section_id)
    if sec is None:
        return f"{draft.policy_section_id} not found"
    before = {"text": sec.text, "version": sec.version}
    sec.text, sec.version, sec.status, sec.approved_date = draft.proposed_text, _bump(sec.version), "Published", today().isoformat()
    session.add(sec)
    audit.record(
        session, actor=f"user:{user.id}", actor_name=user.name, action="published_policy", entity_type="policy", entity_id=sec.id,
        before=before, after={"text": sec.text, "version": sec.version}, extra={"trigger": rid, "draft": draft.id},
    )
    return f"{sec.id} published as v{sec.version}"


def circular_exists(session: Session, cid: str) -> Circular:
    c = session.get(Circular, cid)
    if not c:
        raise ApiError(404, f"{cid} not found")
    return c
