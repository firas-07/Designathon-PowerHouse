"""Load reference data (users, policies, controls, sources, settings) and register the sample circulars.

Idempotent: safe to call on every start.
"""
from __future__ import annotations

import csv
import json
import re
from pathlib import Path

from sqlmodel import Session, select

from app.config import BACKEND_DIR, get_settings
from app.models.tables import (
    Circular,
    Clause,
    Control,
    PolicySection,
    Setting,
    Source,
    User,
)
from app.services import audit
from app.services.ingest import ingest_pdf, sha256_file
from app.services.util import jdump, next_id, parse_date

DATA = BACKEND_DIR / "data"

ADMIN = ("admin@example.com", "Admin User", "admin", "System Admin", "IT")
ENTITY_FALLBACK = "Hexa FinServ Ltd. is a fictional Indian financial services group and a Data Fiduciary under the DPDP Act, 2023."


SOURCES = [
    ("RBI", "Reserve Bank of India", "Master Directions, circulars, notifications"),
    ("SEBI", "Securities and Exchange Board of India", "Circulars and frameworks"),
    ("IRDAI", "Insurance Regulatory and Development Authority of India", "Guidelines and circulars"),
    ("MeitY", "Ministry of Electronics and IT", "DPDP Act, DPDP Rules, notifications"),
]

_POL_HEAD = re.compile(r"^##\s+(POL-\d+)\s+(.+)$")
_SEC_HEAD = re.compile(r"^###\s+(POL-\d+§\d+)\s+(.+)$")
# "Owner: Name (Role) <email>" or "Owner: Name (Role) | email" (the second form is how a PDF/Word handbook usually prints it)
_OWNER = re.compile(r"^Owner:\s*(.+?)\s*(?:[<|]\s*([^\s<>|]+@[^\s<>|]+)\s*>?)?\s*$")
_PDF_POL = re.compile(r"^(POL-\d+)\s+(\S.*)$")
_PDF_SEC = re.compile(r"^(POL-\d+§\d+)\s+(\S.*)$")
_PAGE_FOOTER = re.compile(r"\bPage\s+\d+\s+of\s+\d+\s*$", re.IGNORECASE)
_DOT_LEADER = re.compile(r"(\.\s?){4,}\s*\d*\s*$")


def normalise_handbook_text(text: str, repeat_pages: list[list[str]] | None = None) -> str:
    """Turn text extracted from a PDF/Word handbook into the structured form the parser reads.

    'POL-03 Incident Response Policy' becomes '## POL-03 ...' and 'POL-03§2 Incident Reporting' becomes '### POL-03§2 ...'.
    Page footers ('Page 3 of 12'), table-of-contents lines (dot leaders) and any line repeated on most pages (running
    headers/footers; pass the per-page lines in `repeat_pages`) are dropped so they don't end up inside policy text.
    Text that is already structured with '##'/'###' is left as it is."""
    repeated: set[str] = set()
    if repeat_pages and len(repeat_pages) >= 3:
        counts: dict[str, int] = {}
        for page in repeat_pages:
            for key in {re.sub(r"\d+", "#", ln.strip()) for ln in page if ln.strip()}:
                counts[key] = counts.get(key, 0) + 1
        repeated = {k for k, n in counts.items() if n >= max(3, len(repeat_pages) // 2)}
    out: list[str] = []
    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            out.append("")
            continue
        if _PAGE_FOOTER.search(line) or _DOT_LEADER.search(line) or line.lower() in ("contents", "table of contents"):
            continue
        if repeated and re.sub(r"\d+", "#", line) in repeated and not line.startswith(("##", "POL-")):
            continue
        if not line.startswith("#"):
            if m := _PDF_SEC.match(line):
                line = f"### {m.group(1)} {m.group(2)}"
            elif m := _PDF_POL.match(line):
                line = f"## {m.group(1)} {m.group(2)}"
        out.append(line)
    return "\n".join(out)

_HB_VERSION = re.compile(r"Handbook version\s+([\d.]+).*?Approved by the Board on\s+(\d{1,2}\s+\w+\s+\d{4})", re.IGNORECASE)


def handbook_preamble(path: Path) -> str:
    return handbook_preamble_text(path.read_text(encoding="utf-8"))


def handbook_preamble_text(text: str) -> str:
    """Text before the first '## POL-' heading, used as the entity profile for the applicability check."""
    lines: list[str] = []
    for line in text.splitlines():
        if _POL_HEAD.match(line):
            break
        if line.startswith("# ") or line.strip() in ("", "---"):
            continue
        lines.append(re.sub(r"^>\s*", "", line).replace("**", "").strip())
    return " ".join(x for x in lines if x)


def parse_handbook(path: Path) -> list[PolicySection]:
    return parse_handbook_text(path.read_text(encoding="utf-8"))


def parse_handbook_text(text: str) -> list[PolicySection]:
    """Format: '## POL-01 Name' / '### POL-01§1 Heading' / 'Owner: Name (Role)' / text."""
    version, approved = "1.0", ""
    if m := _HB_VERSION.search(text):
        version = m.group(1)
        approved = parse_date(m.group(2)).isoformat() if parse_date(m.group(2)) else ""
    out: list[PolicySection] = []
    pol_id = pol_name = ""
    sec: dict | None = None

    def close() -> None:
        if sec:
            out.append(
                PolicySection(
                    id=sec["id"], policy_id=pol_id, policy_name=pol_name, heading=sec["heading"], text=" ".join(sec["lines"]),
                    owner=sec["owner"], owner_email=sec["email"], version=version, status="Published", approved_date=approved,
                )
            )

    for line in text.splitlines():
        if m := _POL_HEAD.match(line):
            close()
            sec = None
            pol_id, pol_name = m.group(1), m.group(2).strip()
        elif m := _SEC_HEAD.match(line):
            close()
            sec = {"id": m.group(1), "heading": m.group(2).strip(), "lines": [], "owner": "", "email": ""}
        elif sec is not None and (om := _OWNER.match(line.strip())) and not sec["lines"] and not sec["owner"]:
            sec["owner"] = om.group(1).strip()
            sec["email"] = (om.group(2) or "").strip()
        elif sec is not None and line.strip() and line.strip() != "---":
            sec["lines"].append(line.strip())
    close()
    return out


BOOTSTRAP_OFFICER = ("compliance@example.com", "Compliance Officer", "compliance_officer", "Compliance Officer", "Compliance")


def seed_reference_data(session: Session) -> dict:
    """Empty-platform bootstrap only: two sign-in users (admin + compliance officer), regulator sources and settings.
    Policies, controls and circulars are uploaded by the customer (Admin screens / Upload screen)."""
    s = get_settings()
    n = {"users": 0}
    for uid, name, role, title, dept in (ADMIN, BOOTSTRAP_OFFICER):
        if not session.get(User, uid):
            session.add(User(id=uid, name=name, role=role, title=title, department=dept))
            n["users"] += 1
    for u in session.exec(select(User).where(User.status != "Active")):  # older rows created as "Invited": every user is simply Active
        audit.record(session, action="activated_user", entity_type="user", entity_id=u.id, before={"status": u.status}, after={"status": "Active"}, actor="system:seed")
        u.status = "Active"
        session.add(u)
    for code, name, scope in SOURCES:
        if not session.get(Source, code):
            session.add(Source(code=code, name=name, scope=scope, monitoring=True, last_checked=""))
    defaults = {
        "entity_profile": "",
        "confidence_threshold": str(s.confidence_low_threshold),
        "review_sla_days": str(s.review_sla_days),
        "block_unverified": "true",
        "model_label": s.llm_model,
    }
    for k, v in defaults.items():
        if not session.get(Setting, k):
            session.add(Setting(key=k, value=v))
    session.commit()
    return n


def import_handbook(session: Session, text: str, actor: dict | None = None) -> dict:
    """Upload a policy handbook (markdown: '## POL-01 Name' / '### POL-01§1 Heading' / 'Owner: Name (Role)' / body).
    New sections are added; sections that already exist are replaced. Uploading never creates users: only an admin adds people under Users & Roles."""
    sections = parse_handbook_text(text)
    if not sections:
        raise ValueError("No policy sections found. Expected '## POL-01 Name' then '### POL-01§1 Heading' headings.")
    added = updated = 0
    for sec in sections:
        cur = session.get(PolicySection, sec.id)
        if cur:
            cur.policy_name, cur.heading, cur.text, cur.owner, cur.owner_email = sec.policy_name, sec.heading, sec.text, sec.owner, sec.owner_email
            session.add(cur)
            updated += 1
        else:
            session.add(sec)
            added += 1
    session.flush()
    prof = session.get(Setting, "entity_profile")
    pre = handbook_preamble_text(text)
    if pre and (not prof or not prof.value.strip()):
        prof = prof or Setting(key="entity_profile")
        prof.value = pre
        session.add(prof)
    audit.record(session, action="imported_handbook", entity_type="policy", entity_id="handbook",
                 after={"sections_added": added, "sections_updated": updated}, **(actor or {"actor": "system:seed"}))
    session.commit()
    return {"sections": len(sections), "added": added, "updated": updated}


CONTROL_COLUMNS = ("control_id", "control_name", "description", "control_owner", "owner_email", "system", "frequency", "last_tested", "test_result", "linked_policy")


def import_controls(session: Session, text: str, actor: dict | None = None) -> dict:
    """Upload a control register CSV (columns: control_id, control_name, description, control_owner, owner_email, system,
    frequency, last_tested, test_result, linked_policy). Existing control_ids are replaced. Uploading never creates users."""
    rows = list(csv.DictReader(text.lstrip("\ufeff").splitlines()))
    missing = [c for c in ("control_id", "control_name") if not rows or c not in rows[0]]
    if not rows or missing:
        raise ValueError("CSV must have a header row with at least: " + ", ".join(CONTROL_COLUMNS))
    added = updated = 0
    controls: list[Control] = []
    for row in rows:
        data = {k: (row.get(k) or "").strip() for k in CONTROL_COLUMNS}
        if not data["control_id"]:
            continue
        c = Control(**data)
        controls.append(c)
        if session.get(Control, c.control_id):
            session.merge(c)
            updated += 1
        else:
            session.add(c)
            added += 1
    session.flush()
    audit.record(session, action="imported_controls", entity_type="control", entity_id="register",
                 after={"controls_added": added, "controls_updated": updated}, **(actor or {"actor": "system:seed"}))
    session.commit()
    return {"controls": len(controls), "added": added, "updated": updated}


def load_reference_files(session: Session, handbook: Path, controls: Path) -> None:
    """Used by tests and scripts to load a handbook + register from files."""
    import_controls(session, controls.read_text(encoding="utf-8"))
    import_handbook(session, handbook.read_text(encoding="utf-8"))


def validate_reference_data(session: Session) -> list[str]:
    """Checklist from the demo-data skill: control.linked_policy must exist in the handbook (policy or section id)."""
    ids = {p.id for p in session.exec(select(PolicySection))} | {p.policy_id for p in session.exec(select(PolicySection))}
    return [f"{c.control_id} links to missing policy {c.linked_policy}" for c in session.exec(select(Control)) if c.linked_policy not in ids]


def register_circular(
    session: Session, pdf_path: Path, meta: dict, actor: str = "user:system", actor_name: str = ""
) -> Circular:
    """Ingest a PDF (code only, no LLM): create the Circular + its Clauses."""
    cid = next_id(session, "CIR")
    num = cid.split("-")[1]
    clauses = ingest_pdf(pdf_path, int(meta.get("page_start") or 1), int(meta.get("page_end") or 0), meta.get("ref_style", "para"))
    circ = Circular(
        id=cid,
        regulator=meta.get("regulator", "Other"),
        reference_no=meta.get("reference_no", ""),
        title=meta.get("title") or pdf_path.stem,
        issue_date=meta.get("issue_date", "") or "",
        effective_date=meta.get("effective_date") or None,
        source_url=meta.get("source_url", ""),
        file_name=pdf_path.name,
        page_start=int(meta.get("page_start") or 1),
        page_end=int(meta.get("page_end") or 0),
        ref_style=meta.get("ref_style", "para"),
        note=meta.get("note", ""),
        text_sha256=sha256_file(pdf_path),
        status="new",
    )
    session.add(circ)
    session.flush()
    for i, c in enumerate(clauses, 1):
        session.add(Clause(id=f"CL-{num}-{i:03d}", circular_id=cid, clause_ref=c.ref, page_start=c.page_start, page_end=c.page_end, text=c.text))
    audit.record(
        session, actor=actor, actor_name=actor_name, action="uploaded_circular", entity_type="circular", entity_id=cid,
        circular_id=cid, after={"file": pdf_path.name, "clauses": len(clauses), "sha256": circ.text_sha256[:16]},
    )
    session.commit()
    return circ


def register_sample_circulars(session: Session) -> list[str]:
    """Register every data/circulars/*.pdf that has a .meta.json and is not registered yet."""
    created: list[str] = []
    have = {c.file_name for c in session.exec(select(Circular))}
    for meta_file in sorted((DATA / "circulars").glob("*.meta.json")):
        pdf = meta_file.with_name(meta_file.name.replace(".meta.json", ".pdf"))
        if pdf.exists() and pdf.name not in have:
            meta = json.loads(meta_file.read_text(encoding="utf-8"))
            created.append(register_circular(session, pdf, meta, actor="system:seed").id)
    return created


def sample_circular_files() -> list[dict]:
    out = []
    for meta_file in sorted((DATA / "circulars").glob("*.meta.json")):
        pdf = meta_file.with_name(meta_file.name.replace(".meta.json", ".pdf"))
        if pdf.exists():
            out.append({"file_name": pdf.name, **json.loads(meta_file.read_text(encoding="utf-8"))})
    return out


def dumps(o) -> str:  # re-export for scripts
    return jdump(o)
