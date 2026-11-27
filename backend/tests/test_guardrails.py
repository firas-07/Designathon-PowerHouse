"""Golden-rule checks (CLAUDE.md §2): citations verified in code, confidence capped, human-only approval,
append-only hash-chained audit."""
import re
from pathlib import Path

from sqlalchemy import text
from sqlmodel import Session

from app.db import engine, init_db
from app.services import audit
from app.services.citations import band, cap_confidence, verify
from app.services.ingest import ingest_pdf

APP = Path(__file__).resolve().parent.parent / "app"
DATA = Path(__file__).resolve().parent.parent / "data" / "circulars"


def test_verify_exact_and_whitespace_and_quotes():
    clause = "(6) In the event of a personal data breach, the Data Fiduciary shall give the Board and each affected Data Principal, intimation of such breach"
    assert verify("the Data Fiduciary shall give the Board and each affected Data Principal", clause) == (True, 1.0)
    assert verify("the  Data Fiduciary\nshall give the Board", clause)[0]  # whitespace-insensitive


def test_verify_rejects_invented_quote():
    ok, score = verify("the Data Fiduciary must notify the regulator within 24 hours", "Every request made to a Data Principal for consent shall be accompanied by a notice.")
    assert ok is False and score < 0.9


def test_unverified_citation_caps_confidence_and_bands():
    assert cap_confidence(0.95, False) == 0.3
    assert cap_confidence(0.95, True) == 0.95
    assert band(0.85) == "High" and band(0.7) == "Medium" and band(0.4) == "Low"


def test_ingest_real_dpdp_pdf_keeps_printed_clause_refs():
    clauses = ingest_pdf(DATA / "DPDP_Act_2023.pdf", 1, 12, "section")
    by_ref = {c.ref: c for c in clauses}
    assert "Section 8(6)" in by_ref and "intimation of such breach" in by_ref["Section 8(6)"].text
    assert by_ref["Section 8(6)"].page_start == 7
    assert "Section 5(1)" in by_ref  # gazette margin note ("Notice. 5. (1) ...") must not hide the section


def test_agents_never_set_a_human_review_status():
    """Golden Rule 4: only services/review.py may set approved/edited/rejected."""
    bad = re.compile(r"review_status\s*=\s*[\"'](approved|edited|rejected)[\"']")
    offenders = [str(p.relative_to(APP)) for p in (APP / "agents").glob("*.py") if bad.search(p.read_text())]
    assert offenders == []


def test_no_code_deletes_or_updates_audit_events():
    """Golden Rule 5: the audit table is append-only (no delete/update code exists)."""
    offenders = []
    for p in APP.rglob("*.py"):
        src = p.read_text()
        if re.search(r"delete\(\s*AuditEvent", src) or re.search(r"update\(\s*AuditEvent", src):
            offenders.append(str(p))
    assert offenders == []


def test_audit_chain_verifies_and_detects_tampering():
    init_db()
    with Session(engine) as s:
        for i in range(3):
            audit.record(s, actor="agent:test", action=f"step_{i}", entity_type="circular", entity_id="CIR-X", after={"n": i}, model="m", prompt_version="v1")
        s.commit()
        assert audit.verify_chain(s)["ok"] is True
        original = s.execute(text("select after from auditevent where action = 'step_1'")).scalar_one()
        s.execute(text("update auditevent set after = '{\"n\": 999}' where action = 'step_1'"))
        s.commit()
        res = audit.verify_chain(s)
        s.execute(text("update auditevent set after = :a where action = 'step_1'"), {"a": original})  # restore: other tests share this DB
        s.commit()
        assert res["ok"] is False and res["first_broken_id"] is not None
        assert audit.verify_chain(s)["ok"] is True
