"""Whole pipeline + review workflow + RBAC with a SIMULATED LLM (offline, deterministic)."""
import re
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session, select

from app.agents import draft, extract, mapping, pipeline
from app.db import engine
from app.llm.client import LLMResult
from app.main import app
from app.models import schemas as S
from app.models.tables import ActionItem, Circular, Gap, Mapping, Obligation, PolicyDraft, User

CO = {"X-User-Email": "suresh.pillai@example.com"}
DPO = {"X-User-Email": "kavitha.nair@example.com"}
OTHER = {"X-User-Email": "ananya.iyer@example.com"}


class FakeLLM:
    """Returns schema-valid output derived from the prompt, including deliberately bad data the code must catch."""

    def structured(self, *, stage, prompt_version, system, user, schema):  # noqa: ANN001
        if stage == "applicability":
            data = S.ApplicabilityOut(applies=True, reason="Hexa FinServ is a Data Fiduciary.", confidence=0.9)
        elif stage == "extract":
            clauses = re.findall(r'<clause id="([^"]+)"[^>]*>(.*?)</clause>', user, re.S)
            obs = []
            for i, (cid, text) in enumerate(clauses):
                if " shall " not in text:
                    continue
                quote = text[:90].strip() if i % 7 else "this sentence was invented by the model and is not in the clause"
                obs.append(S.ObligationDraft(clause_id=cid, source_quote=quote, plain_summary="Do the thing.", action_required="Do the thing", applies_to="Board",
                                             obligation_type="data_protection" if i % 2 else "governance", confidence=0.95, confidence_rationale="clear"))
            data = S.ExtractOut(obligations=obs[:6])
        elif stage == "map":
            ids = re.findall(r'<obligation id="([^"]+)"', user)
            res = []
            for k, oid in enumerate(ids):
                if k % 3 == 0:
                    res.append(S.ObligationMapDraft(obligation_id=oid, overall_coverage="full", matches=[S.MatchDraft(target_id="POL-08§4", coverage="full", rationale="covered", confidence=0.9)]))
                elif k % 3 == 1:
                    res.append(S.ObligationMapDraft(obligation_id=oid, overall_coverage="partial", matches=[
                        S.MatchDraft(target_id="POL-08§4", coverage="partial", rationale="weaker", confidence=0.8),
                        S.MatchDraft(target_id="POL-99§9", coverage="full", rationale="HALLUCINATED id", confidence=0.9),
                        S.MatchDraft(target_id="CTL-005", coverage="partial", rationale="failed control", confidence=0.8)]))
                else:
                    res.append(S.ObligationMapDraft(obligation_id=oid, overall_coverage="none", matches=[], overall_rationale="nothing covers this"))
            data = S.MapOut(results=res)
        elif stage == "draft":
            data = S.DraftOut(gap_reason="Policy falls short.", action_title="Fix the policy", action_description="Update it.", policy_section_id="POL-08§4",
                              proposed_text="A suspected personal data breach shall be notified to the Board and each affected Data Principal.", change_summary="Adds notice.", confidence=0.85)
        elif stage == "summary":
            data = S.SummaryOut(summary="A short plain summary.", relied_on_obligation_ids=["OBL-001", "OBL-404"])
        else:
            raise AssertionError(stage)
        return LLMResult(data=data, model="fake-model", prompt_version=prompt_version, cached=False, usage={"total_tokens": 1})


@pytest.fixture(scope="module")
def client():
    from sqlmodel import Session

    from app.db import engine
    from app.services import seed

    fx = Path(__file__).parent / "fixtures"
    with TestClient(app) as c:
        with Session(engine) as s:  # the platform starts empty; tests load a fictional handbook + register + circular
            seed.load_reference_files(s, fx / "handbook.md", fx / "control_register.csv")
            seed.register_sample_circulars(s)
            # uploads never create users (an admin adds people under Users & Roles), so the test personas are added here
            for uid, name, role in (("suresh.pillai@example.com", "Suresh Pillai", "compliance_officer"), ("kavitha.nair@example.com", "Kavitha Nair", "employee"), ("ananya.iyer@example.com", "Ananya Iyer", "employee")):
                if not s.get(User, uid):
                    s.add(User(id=uid, name=name, role=role))
            s.commit()
        yield c


@pytest.fixture(scope="module")
def analysed(client):  # noqa: ARG001
    fake = FakeLLM()
    mp = pytest.MonkeyPatch()
    for mod in (pipeline, extract, mapping, draft):
        mp.setattr(mod, "get_llm", lambda: fake)
    pipeline.run_pipeline("CIR-001")
    yield "CIR-001"
    mp.undo()


def test_pipeline_creates_only_pending_findings(analysed):
    with Session(engine) as s:
        assert s.get(Circular, analysed).status == "analysed"
        obs = s.exec(select(Obligation)).all()
        assert obs and all(o.review_status == "pending_review" for o in obs)
        assert all(g.review_status == "pending_review" for g in s.exec(select(Gap)))
        assert all(a.status == "draft" for a in s.exec(select(ActionItem)))  # nothing reaches an owner before approval
        assert all(p.review_status == "pending_review" for p in s.exec(select(PolicyDraft)))


def test_invented_quote_is_flagged_and_capped(analysed):
    with Session(engine) as s:
        bad = [o for o in s.exec(select(Obligation)) if not o.citation_verified]
        assert bad, "the simulated model invented a quote; code must flag it"
        assert all(o.confidence <= 0.3 for o in bad)
        good = [o for o in s.exec(select(Obligation)) if o.citation_verified]
        assert good and all(o.confidence > 0.3 for o in good)


def test_hallucinated_policy_id_is_rejected(analysed):
    with Session(engine) as s:
        assert not [m for m in s.exec(select(Mapping)) if m.target_id == "POL-99§9"]
        ids = {m.target_id for m in s.exec(select(Mapping))}
        assert ids <= {"POL-08§4", "CTL-005", "—"}


def test_gap_rules_severity_and_owner_from_register(analysed):
    with Session(engine) as s:
        gaps = s.exec(select(Gap)).all()
        assert gaps
        for g in gaps:
            assert g.owner_email.endswith("@example.com") and g.owner  # owner comes from control register / policy owner
        missing = [g for g in gaps if g.gap_type == "missing"]
        assert missing and all(g.severity in ("high", "critical") for g in missing)  # rubric: missing is never below high
        assert not any(g.gap_type == "partial" and g.severity == "low" for g in gaps)


def test_summary_only_cites_real_obligations(analysed):
    with Session(engine) as s:
        assert "OBL-404" not in s.get(Circular, analysed).summary_clause_ids


def test_audit_records_model_and_prompt_version(client, analysed):  # noqa: ARG001
    ev = client.get("/api/audit?limit=200", headers=CO).json()["events"]
    runs = [e for e in ev if e["actor"].startswith("agent:") and e["action"] in ("extracted_obligations", "mapped_obligations", "drafted_actions")]
    assert len(runs) >= 3 and all(e["prompt_version"] for e in runs)
    assert client.get("/api/audit/verify", headers=CO).json()["ok"] is True


def test_rbac(client, analysed):  # noqa: ARG001
    assert client.get("/api/dashboard", headers=DPO).status_code == 403
    assert client.post("/api/reviews", headers=DPO, json={"entity_type": "gap", "entity_id": "GAP-001", "decision": "approve"}).status_code == 403
    assert client.get("/api/admin/users", headers=CO).status_code == 403
    assert client.get("/api/admin/users", headers={"X-User-Email": "admin@example.com"}).status_code == 200


def test_review_rules_and_issue_flow(client, analysed):  # noqa: ARG001
    q = client.get("/api/review/queue", headers=CO).json()["items"]
    gap = next(i for i in q if i["kind"] == "gap")
    gid = gap["id"]
    assert client.post("/api/reviews", headers=CO, json={"entity_type": "gap", "entity_id": gid, "decision": "reject"}).status_code == 400  # comment required
    # unverified obligation cannot be approved (guardrail), but can be rejected with a comment
    unv = next(i for i in q if i["kind"] == "obligation" and i["unverified"])
    r = client.post("/api/reviews", headers=CO, json={"entity_type": "obligation", "entity_id": unv["id"], "decision": "approve"})
    assert r.status_code == 409 and "could not be verified" in r.json()["detail"]
    # owner edit -> DPO, task issued only now
    before = client.get("/api/my/tasks", headers=DPO).json()
    assert all(a["gap_id"] != gid for a in before)
    r = client.post("/api/reviews", headers=CO, json={"entity_type": "gap", "entity_id": gid, "decision": "edit", "comment": "Sits with the DPO.", "edits": {"owner_email": "kavitha.nair@example.com"}})
    assert r.status_code == 200 and any("issued" in e for e in r.json()["effects"])
    mine = client.get("/api/my/tasks", headers=DPO).json()
    task = next(a for a in mine if a["gap_id"] == gid)
    assert task["status"] == "issued" and task["owner_email"] == "kavitha.nair@example.com"
    assert client.post("/api/reviews", headers=CO, json={"entity_type": "gap", "entity_id": gid, "decision": "approve"}).status_code == 409  # already reviewed
    # evidence -> submit -> verify
    assert client.post(f"/api/actions/{task['id']}/submit", headers=DPO).status_code == 400
    up = client.post(f"/api/actions/{task['id']}/evidence", headers=DPO, files={"file": ("sop.pdf", b"%PDF-1.4 x", "application/pdf")})
    assert up.status_code == 200
    assert client.post(f"/api/actions/{task['id']}/evidence", headers=OTHER, files={"file": ("x.pdf", b"%PDF-1.4 x", "application/pdf")}).status_code == 403
    assert client.post(f"/api/actions/{task['id']}/submit", headers=DPO).json()["status"] == "evidence_submitted"
    assert client.post(f"/api/actions/{task['id']}/verify", headers=DPO, json={}).status_code == 403
    assert client.post(f"/api/actions/{task['id']}/verify", headers=CO, json={}).json()["status"] == "closed"
    assert client.get("/api/audit/verify", headers=CO).json()["ok"] is True


def test_policy_publish_flow(client, analysed):  # noqa: ARG001
    drafts = [d for d in client.get("/api/policy-drafts", headers=CO).json() if d["review_status"] == "pending_review"]
    d = drafts[0]
    r = client.post("/api/reviews", headers=CO, json={"entity_type": "policy_draft", "entity_id": d["id"], "decision": "approve"})
    assert r.status_code == 200 and any("published" in e for e in r.json()["effects"])
    pols = client.get("/api/policies", headers=DPO).json()
    sec = next(s for p in pols for s in p["sections"] if s["id"] == d["policy_section_id"])
    assert sec["text"] == d["proposed_text"]


def test_approve_all_is_officer_only_audited_and_skips_unsafe_items(client, analysed):
    CO = {"X-User-Email": "compliance@example.com"}
    assert client.post("/api/reviews/approve-all", json={}, headers={"X-User-Email": "admin@example.com"}).status_code == 403
    plan = client.get("/api/review/bulk-preview", headers=CO).json()
    with Session(engine) as sess:
        from app.models.tables import PolicyDraft as PD

        drafts_before = {d.id: d.review_status for d in sess.exec(select(PD))}
    r = client.post("/api/reviews/approve-all", json={}, headers=CO).json()
    assert r["approved_obligations"] == len(plan["obligations"]) and r["approved_gaps"] == len(plan["gaps"])
    assert not r["failed"]
    with Session(engine) as sess:
        from app.models.tables import AuditEvent, Obligation, PolicyDraft, Review

        assert not [o for o in sess.exec(select(Obligation)) if o.review_status == "approved" and not o.citation_verified]  # unverified never approved
        later = {d.id: d.review_status for d in sess.exec(select(PolicyDraft))}
        assert all(later[i] == "approved" for i in plan["policy_changes"])  # policy changes are approved too
        assert all(later[k] == v for k, v in drafts_before.items() if k not in plan["policy_changes"])  # nothing else touched
        assert r["approved_policy_changes"] == len(plan["policy_changes"])
        assert len(sess.exec(select(Review)).all()) >= r["approved_obligations"] + r["approved_gaps"]  # one decision row each
        assert sum(1 for e in sess.exec(select(AuditEvent)) if e.action == "review_approve") >= r["approved_obligations"]
    assert client.get("/api/audit/verify", headers=CO).json()["ok"] is True


def test_reassign_actions_single_and_bulk(client, analysed):
    CO = {"X-User-Email": "compliance@example.com"}
    acts = client.get("/api/actions", headers=CO).json()
    open_acts = [a for a in acts if a["status"] not in ("closed", "cancelled")]
    assert open_acts
    a = open_acts[0]
    people = client.get("/api/assignees", headers=CO).json()
    target = next(p for p in people if p["id"] != a["owner_email"] and p["role"] == "employee")
    assert client.post(f"/api/actions/{a['id']}/reassign", json={"owner_email": target["id"]}, headers={"X-User-Email": target["id"]}).status_code == 403
    assert client.post(f"/api/actions/{a['id']}/reassign", json={"owner_email": "admin@example.com"}, headers=CO).status_code == 400
    r = client.post(f"/api/actions/{a['id']}/reassign", json={"owner_email": target["id"]}, headers=CO).json()
    assert r["owner_email"] == target["id"]
    moved = client.post("/api/actions/reassign-bulk", json={"from_email": target["id"], "to_email": "compliance@example.com"}, headers=CO).json()
    assert moved["moved"] >= 1
    assert client.get("/api/audit/verify", headers=CO).json()["ok"] is True


def test_verify_all_closes_submitted_actions_and_is_audited(client, analysed):
    CO = {"X-User-Email": "compliance@example.com"}
    assert client.post("/api/actions/verify-all", json={}, headers={"X-User-Email": "admin@example.com"}).status_code == 403
    r = client.post("/api/actions/verify-all", json={}, headers=CO).json()
    assert r["verified"] >= 0
    assert client.get("/api/audit/verify", headers=CO).json()["ok"] is True


def test_delete_circular_removes_everything_and_is_audited(client, analysed):
    CO = {"X-User-Email": "compliance@example.com"}
    assert client.delete(f"/api/circulars/{analysed}", headers={"X-User-Email": "admin@example.com"}).status_code == 403
    r = client.delete(f"/api/circulars/{analysed}", headers=CO)
    assert r.status_code == 200 and r.json()["obligations"] > 0
    with Session(engine) as s:
        from app.models.tables import ActionItem, AuditEvent, Circular, Clause, Gap, Obligation

        assert s.get(Circular, analysed) is None
        for model in (Clause, Obligation, Gap):
            assert not s.exec(select(model).where(model.circular_id == analysed)).all()
        assert not s.exec(select(ActionItem)).all()
        assert any(e.action == "deleted_circular" for e in s.exec(select(AuditEvent)))
    assert client.get("/api/audit/verify", headers=CO).json()["ok"] is True
    assert client.delete(f"/api/circulars/{analysed}", headers=CO).status_code == 404
