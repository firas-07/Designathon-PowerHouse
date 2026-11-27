"""Users & Roles: invite (validated), edit, delete, audit, and the 'not added' sign-in gate."""
from fastapi.testclient import TestClient
from sqlmodel import Session, select

from app.api.admin import check_email
from app.db import engine
from app.main import app
from app.models.tables import AuditEvent, User
from app.services import directory

ADMIN = {"X-User-Email": "admin@example.com"}


def _client():
    return TestClient(app)


def test_validate_format_and_unavailable_without_azure():
    with _client() as c:
        bad = c.get("/api/admin/users/validate", params={"email": "not-an-email"}, headers=ADMIN).json()
        ok = c.get("/api/admin/users/validate", params={"email": "new.person@hexaware.com"}, headers=ADMIN).json()
    assert bad["state"] == "invalid_format" and not bad["valid"]
    # demo mode: Azure AD not connected -> may invite, but not "verified"
    assert ok["state"] == "unavailable" and ok["valid"] and not ok["verified"]


def test_validate_requires_admin():
    with _client() as c:
        r = c.get("/api/admin/users/validate", params={"email": "a@b.com"}, headers={"X-User-Email": "compliance@example.com"})
    assert r.status_code == 403


def test_invite_requires_name_when_azure_cannot_supply_one_and_requires_role():
    with _client() as c:  # demo mode: Azure AD not connected, so no display name is available
        no_name = c.post("/api/admin/users", json={"email": "no.name@hexaware.com", "role": "employee"}, headers=ADMIN)
        no_role = c.post("/api/admin/users", json={"email": "no.role@hexaware.com", "name": "No Role"}, headers=ADMIN)
        ok = c.post("/api/admin/users", json={"email": "typed.name@hexaware.com", "name": "Typed Name", "role": "employee"}, headers=ADMIN)
        c.delete("/api/admin/users/typed.name@hexaware.com", headers=ADMIN)
    assert no_name.status_code == 400 and "Name is required" in no_name.json()["detail"]
    assert no_role.status_code == 422
    assert ok.status_code == 200 and ok.json()["name"] == "Typed Name"


def test_azure_not_found_blocks_invite(monkeypatch):
    monkeypatch.setattr(directory, "lookup", lambda e: {"state": "not_found", "message": "not in azure"})
    with _client() as c:
        r = c.post("/api/admin/users", json={"email": "ghost@hexaware.com", "role": "employee"}, headers=ADMIN)
    assert r.status_code == 400 and "not in azure" in r.json()["detail"]
    with Session(engine) as s:
        assert s.get(User, "ghost@hexaware.com") is None


def test_invite_uses_azure_profile_edit_and_delete_are_audited(monkeypatch):
    monkeypatch.setattr(directory, "lookup", lambda e: {"state": "valid", "message": "ok", "name": "Asha Rao", "title": "DPO", "department": "Legal"})
    with _client() as c:
        r = c.post("/api/admin/users", json={"email": "Asha.Rao@Hexaware.com", "name": "ignored", "role": "employee"}, headers=ADMIN)
        assert r.status_code == 200, r.text
        assert r.json()["name"] == "Asha Rao" and r.json()["id"] == "asha.rao@hexaware.com" and r.json()["status"] == "Active"
        assert c.post("/api/admin/users", json={"email": "asha.rao@hexaware.com", "role": "employee"}, headers=ADMIN).status_code == 409
        e = c.patch("/api/admin/users/asha.rao@hexaware.com", json={"role": "compliance_officer", "title": "Head of Compliance"}, headers=ADMIN)
        assert e.status_code == 200 and e.json()["role"] == "compliance_officer" and e.json()["title"] == "Head of Compliance"
        assert c.patch("/api/admin/users/asha.rao@hexaware.com", json={"name": "  "}, headers=ADMIN).status_code == 400
        d = c.delete("/api/admin/users/asha.rao@hexaware.com", headers=ADMIN)
        assert d.status_code == 200
        assert c.delete("/api/admin/users/asha.rao@hexaware.com", headers=ADMIN).status_code == 404
    with Session(engine) as s:
        actions = [a.action for a in s.exec(select(AuditEvent).where(AuditEvent.entity_id == "asha.rao@hexaware.com").order_by(AuditEvent.id))]
        assert s.get(User, "asha.rao@hexaware.com") is None
    assert actions == ["invited_user", "edited_user", "deleted_user"]


def test_cannot_delete_or_demote_yourself():
    with _client() as c:
        assert c.delete("/api/admin/users/admin@example.com", headers=ADMIN).status_code == 400
        assert c.patch("/api/admin/users/admin@example.com", json={"role": "employee"}, headers=ADMIN).status_code == 400


def test_check_email_exists():
    with Session(engine) as s:
        assert check_email(s, "ADMIN@example.com")["state"] == "exists"


def test_sso_callback_rejects_unknown_user_and_audits(monkeypatch):
    from app.api import auth as auth_api
    from app.config import get_settings
    from app.services import sso

    cfg = get_settings()
    monkeypatch.setattr(type(cfg), "sso_enabled", property(lambda self: True))
    monkeypatch.setattr(sso, "exchange_code", lambda code, nonce: {"email": "stranger@hexaware.com", "name": "Stranger"})
    state = sso.sign({"s": "st", "n": "nn", "exp": 9999999999})
    with _client() as c:
        c.cookies.set(sso.STATE_COOKIE, state)
        r = c.get("/api/auth/callback", params={"code": "x", "state": "st"}, follow_redirects=False)
    assert r.status_code == 302 and r.headers["location"].startswith("/login?error=not_added&email=stranger%40hexaware.com")
    assert sso.COOKIE not in r.headers.get("set-cookie", "")
    with Session(engine) as s:
        assert s.get(User, "stranger@hexaware.com") is None
        assert any(a.action == "sign_in_denied" for a in s.exec(select(AuditEvent).where(AuditEvent.entity_id == "stranger@hexaware.com")))
    assert auth_api  # imported for monkeypatch side effects


def test_uploading_register_or_handbook_never_creates_users():
    from app.models.tables import Control, PolicySection
    from app.services import seed

    csv_text = (
        "control_id,control_name,description,control_owner,owner_email,system,frequency,last_tested,test_result,linked_policy\n"
        "CTL-TEST-1,Test control,desc,Some Owner,some.owner@example.com,SIEM,Monthly,2026-01-01,Passed,POL-99§1\n"
    )
    handbook = "## POL-99 Test Policy\n### POL-99§1 Test Section\nOwner: Some Owner <some.owner@example.com>\n\nSome text.\n"
    with Session(engine) as s:
        before = len(s.exec(select(User)).all())
        r1 = seed.import_controls(s, csv_text)
        r2 = seed.import_handbook(s, handbook)
        assert "users_added" not in r1 and "users_added" not in r2
        assert len(s.exec(select(User)).all()) == before
        assert s.get(User, "some.owner@example.com") is None
        for obj in (s.get(Control, "CTL-TEST-1"), s.get(PolicySection, "POL-99§1")):
            if obj:
                s.delete(obj)
        s.commit()


def test_delete_all_policies_and_controls_admin_only_and_audited():
    from app.models.tables import Control, PolicySection
    from app.services import seed

    csv_text = (
        "control_id,control_name,description,control_owner,owner_email,system,frequency,last_tested,test_result,linked_policy\n"
        "CTL-DEL-1,Del control,d,Owner,o@example.com,SIEM,Monthly,2026-01-01,Passed,POL-98§1\n"
    )
    handbook = "## POL-98 Del Policy\n### POL-98§1 Del Section\nOwner: Owner <o@example.com>\n\nText.\n"
    with Session(engine) as s:
        seed.import_controls(s, csv_text)
        seed.import_handbook(s, handbook)
    CO_H = {"X-User-Email": "compliance@example.com"}
    with _client() as c:
        assert c.delete("/api/admin/policies", headers=CO_H).status_code == 403
        assert c.delete("/api/admin/controls", headers=CO_H).status_code == 403
        p = c.delete("/api/admin/policies", headers=ADMIN)
        k = c.delete("/api/admin/controls", headers=ADMIN)
        again = c.delete("/api/admin/policies", headers=ADMIN)
    assert p.status_code == 200 and p.json()["deleted"] >= 1
    assert k.status_code == 200 and k.json()["deleted"] >= 1
    assert again.status_code == 404
    with Session(engine) as s:
        assert s.exec(select(PolicySection)).first() is None and s.exec(select(Control)).first() is None
        acts = [a.action for a in s.exec(select(AuditEvent).where(AuditEvent.action.in_(["deleted_all_policies", "deleted_all_controls"])))]
    assert "deleted_all_policies" in acts and "deleted_all_controls" in acts


def test_pdf_style_handbook_text_is_structured_without_footers_or_contents():
    from app.services import seed

    raw = (
        "HEXA\nHandbook version 1.0 | Approved by the Board on 15 March 2025\nContents\nPOL-01 Access Policy . . . . . . . 3\n"
        "POL-01 Access Policy\nPOL-01§1 Joiners\nOwner: Asha Rao (CISO) | asha.rao@example.com\nAccess is removed on the last day.\n"
        "Hexa FinServ Ltd. | Mock policy Page 3 of 4\nPOL-01§2 Reviews\nOwner: Asha Rao (CISO) <asha.rao@example.com>\nReviewed every quarter.\n"
    )
    secs = seed.parse_handbook_text(seed.normalise_handbook_text(raw))
    assert [s.id for s in secs] == ["POL-01§1", "POL-01§2"]
    assert all(s.owner == "Asha Rao (CISO)" and s.owner_email == "asha.rao@example.com" for s in secs)
    assert secs[0].text == "Access is removed on the last day." and secs[0].version == "1.0" and secs[0].approved_date == "2025-03-15"
    assert secs[0].policy_name == "Access Policy"


def test_users_are_always_active_and_old_invited_rows_are_activated():
    from app.services import seed

    with Session(engine) as s:
        s.add(User(id="old.invited@example.com", name="Old Invited", role="employee", status="Invited"))
        s.commit()
        seed.seed_reference_data(s)
        u = s.get(User, "old.invited@example.com")
        assert u.status == "Active"
        assert any(a.action == "activated_user" and a.entity_id == u.id for a in s.exec(select(AuditEvent).where(AuditEvent.entity_id == u.id)))
        s.delete(u)
        s.commit()
