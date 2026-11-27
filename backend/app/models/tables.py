"""All database tables. Contracts must match docs/ARCHITECTURE.md §2.

Conventions: string IDs with prefixes (CIR-, CL-, OBL-, MAP-, GAP-, ACT-, PU-, REV-), timestamps are
ISO-8601 UTC strings, JSON blobs are stored as text (see app.services.util.jdump/jload).
"""
from datetime import UTC, datetime

from sqlmodel import Field, SQLModel


def ts() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


# ── Users / settings ─────────────────────────────────────────
class User(SQLModel, table=True):
    id: str = Field(primary_key=True)  # email
    name: str
    role: str  # admin | compliance_officer | employee
    title: str = ""  # e.g. "DPO", "CISO"
    department: str = ""
    status: str = "Active"  # always Active: a user an admin adds can sign in straight away
    last_active: str = ""


class Setting(SQLModel, table=True):
    key: str = Field(primary_key=True)
    value: str = ""


class Source(SQLModel, table=True):
    code: str = Field(primary_key=True)  # RBI | SEBI | IRDAI | MeitY
    name: str
    scope: str = ""
    monitoring: bool = True
    last_checked: str = ""


class Counter(SQLModel, table=True):
    name: str = Field(primary_key=True)
    value: int = 0


# ── Internal policies and controls (the "answer sheet") ──────
class PolicySection(SQLModel, table=True):
    id: str = Field(primary_key=True)  # POL-05§3
    policy_id: str = Field(index=True)  # POL-05
    policy_name: str
    heading: str
    text: str
    owner: str = ""
    owner_email: str = ""
    version: str = "1.0"
    status: str = "Published"  # Published | Draft
    approved_date: str = ""


class Control(SQLModel, table=True):
    control_id: str = Field(primary_key=True)
    control_name: str
    description: str = ""
    control_owner: str = ""
    owner_email: str = ""
    system: str = ""
    frequency: str = ""
    last_tested: str = ""
    test_result: str = ""
    linked_policy: str = ""


# ── Regulator documents ──────────────────────────────────────
class Circular(SQLModel, table=True):
    id: str = Field(primary_key=True)  # CIR-001
    regulator: str
    reference_no: str = ""
    title: str
    issue_date: str = ""
    effective_date: str | None = None
    source_url: str = ""
    file_name: str = ""
    page_start: int = 1
    page_end: int = 0
    ref_style: str = "para"  # para | section
    note: str = ""
    text_sha256: str = ""
    plain_summary: str = ""
    summary_clause_ids: str = "[]"
    applies: bool | None = None
    applicability_reason: str = ""
    applicability_confidence: float | None = None
    status: str = "new"  # new | processing | analysed | not_applicable | error
    progress_step: int = 0  # 0..6
    progress_log: str = "[]"
    error: str = ""
    ingested_at: str = Field(default_factory=ts)


class Clause(SQLModel, table=True):
    id: str = Field(primary_key=True)  # CL-001-012
    circular_id: str = Field(index=True, foreign_key="circular.id")
    clause_ref: str  # as printed, e.g. "Para 5.3", "Section 8(6)"
    page_start: int
    page_end: int
    text: str


# ── AI findings (every one starts as pending_review) ─────────
class Obligation(SQLModel, table=True):
    id: str = Field(primary_key=True)  # OBL-001
    circular_id: str = Field(index=True, foreign_key="circular.id")
    clause_id: str = Field(foreign_key="clause.id")
    clause_ref: str
    page: int
    source_quote: str
    citation_verified: bool = False
    match_score: float = 0.0
    plain_summary: str
    action_required: str
    applies_to: str = ""
    deadline: str | None = None  # ISO date, when parseable
    deadline_text: str = "Not specified in source"
    obligation_type: str = "other"
    confidence: float = 0.0
    confidence_rationale: str = ""
    review_status: str = "pending_review"
    review_comment: str = ""
    model: str = ""
    prompt_version: str = ""
    created_at: str = Field(default_factory=ts)


class Mapping(SQLModel, table=True):
    id: str = Field(primary_key=True)  # MAP-001
    obligation_id: str = Field(index=True, foreign_key="obligation.id")
    target_type: str  # policy | control
    target_id: str
    coverage: str  # full | partial | none
    outdated: bool = False  # the policy relies on an instrument this obligation repeals/supersedes
    rationale: str = ""
    confidence: float = 0.0
    review_status: str = "pending_review"
    model: str = ""
    prompt_version: str = ""


class Gap(SQLModel, table=True):
    id: str = Field(primary_key=True)  # GAP-001
    obligation_id: str = Field(index=True, foreign_key="obligation.id")
    circular_id: str = Field(index=True)
    gap_type: str  # missing | partial | outdated
    severity: str  # critical | high | medium | low
    severity_rationale: str = ""
    reason: str = ""
    policy_ref: str = ""  # best matched policy/control ids, for display
    owner: str = ""
    owner_email: str = ""
    due_date: str | None = None
    confidence: float = 0.0
    confidence_rationale: str = ""
    review_status: str = "pending_review"
    review_comment: str = ""
    model: str = ""
    prompt_version: str = ""
    created_at: str = Field(default_factory=ts)


class ActionItem(SQLModel, table=True):
    id: str = Field(primary_key=True)  # ACT-001
    gap_id: str = Field(index=True, foreign_key="gap.id")
    obligation_id: str = ""
    circular_id: str = ""
    owner: str = ""
    owner_email: str = ""
    title: str
    description: str = ""
    due_date: str | None = None
    # draft -> issued -> in_progress -> evidence_submitted -> closed ; cancelled when the gap is rejected
    status: str = "draft"
    owner_note: str = ""
    verified_by: str = ""
    model: str = ""
    prompt_version: str = ""
    created_at: str = Field(default_factory=ts)


class Evidence(SQLModel, table=True):
    id: str = Field(primary_key=True)  # EVD-001
    action_id: str = Field(index=True, foreign_key="actionitem.id")
    filename: str
    stored_path: str
    size: int = 0
    uploaded_by: str = ""
    uploaded_at: str = Field(default_factory=ts)


class PolicyDraft(SQLModel, table=True):
    id: str = Field(primary_key=True)  # PU-001
    gap_id: str = Field(index=True, foreign_key="gap.id")
    obligation_id: str = ""
    policy_section_id: str
    current_text: str
    proposed_text: str
    change_summary: str = ""
    citations: str = "[]"  # JSON list of obligation ids
    confidence: float = 0.0
    review_status: str = "pending_review"
    review_comment: str = ""
    model: str = ""
    prompt_version: str = ""
    created_at: str = Field(default_factory=ts)


# ── Human decisions + audit ──────────────────────────────────
class Review(SQLModel, table=True):
    id: str = Field(primary_key=True)  # REV-001
    entity_type: str  # obligation | gap | policy_draft
    entity_id: str = Field(index=True)
    decision: str  # approve | edit | reject
    reviewer: str
    comment: str = ""
    before: str = "{}"
    after: str = "{}"
    ts: str = Field(default_factory=ts)


class AuditEvent(SQLModel, table=True):
    """Append-only, hash-chained. NO update/delete code exists for this table."""

    id: int | None = Field(default=None, primary_key=True)
    ts: str = Field(default_factory=ts)
    actor: str  # "agent:extract" | "user:<email>"
    actor_name: str = ""
    action: str
    entity_type: str = ""
    entity_id: str = ""
    circular_id: str = ""
    before: str = "{}"
    after: str = "{}"
    comment: str = ""
    model: str = ""
    prompt_version: str = ""
    extra: str = "{}"
    prev_hash: str = ""
    hash: str = ""
