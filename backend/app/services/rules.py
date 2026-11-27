"""Deterministic rules that the LLM must not decide alone: severity baseline, owner resolution, due dates,
confidence caps. (docs/ARCHITECTURE.md §2 severity rubric.)
"""
from __future__ import annotations

import re

from sqlmodel import Session, select

from app.models.tables import Circular, Control, Obligation, PolicySection, User
from app.services.util import add_days, days_until, iso, parse_date, today

SEVERITIES = ["low", "medium", "high", "critical"]
COVERAGE_RANK = {"none": 0, "partial": 1, "full": 2}

# Implied-deadline wording: if the clause says this but the model returned no deadline, cap confidence at 0.7
_IMPLIED_DEADLINE = re.compile(
    r"within\s+[\w\- ]{1,30}(hours?|days?|weeks?|months?|years?)|at least (once|twice)|every (\w+ )?(year|month|quarter|six months)|"
    r"(half|quarter)[- ]yearly|annually|by\s+\d{1,2}\w*\s+\w+\s+\d{4}|on or before",
    re.IGNORECASE,
)

_ROLE_DEFAULT = {  # obligation_type -> user title that normally owns it (titles as they appear in the data)
    "data_protection": "DPO",
    "technical_control": "CISO",
    "reporting": "Head Compliance",
    "governance": "Head Compliance",
    "customer_facing": "Customer Service Head",
    "record_keeping": "Head Compliance",
    "other": "Head Compliance",
}


def implies_deadline(clause_text: str) -> bool:
    return bool(_IMPLIED_DEADLINE.search(clause_text or ""))


def baseline_severity(gap_type: str, obligation_type: str, deadline: str | None) -> tuple[str, str]:
    """Return (severity, rationale) from the rubric."""
    d = days_until(deadline)
    soon = d is not None and d <= 30
    if gap_type == "missing":
        if soon:
            return "critical", "Missing entirely and the deadline is within 30 days (or already passed)."
        if obligation_type in ("data_protection", "reporting"):
            return "critical", "Missing entirely, and the duty concerns personal data or reporting to a regulator."
        return "high", "Missing entirely: no policy or control covers this obligation."
    if gap_type in ("partial", "outdated"):
        if obligation_type in ("data_protection", "reporting"):
            return "high", "Covered only partly or by outdated wording, and the duty concerns personal data or reporting to a regulator."
        return "medium", "Covered only partly or by outdated wording."
    return "low", "Wording or documentation only."


def shift_severity(sev: str, adjust: int) -> str:
    i = SEVERITIES.index(sev) + max(-1, min(1, int(adjust or 0)))
    return SEVERITIES[max(0, min(len(SEVERITIES) - 1, i))]


def best_coverage(coverages: list[str]) -> str:
    return max(coverages, key=lambda c: COVERAGE_RANK.get(c, 0)) if coverages else "none"


def resolve_owner(session: Session, obligation: Obligation, control_ids: list[str], policy_ids: list[str]) -> tuple[str, str]:
    """Owner comes from the control register / policy owner / role default - never from the LLM."""
    for cid in control_ids:
        c = session.get(Control, cid)
        if c and c.owner_email:
            return c.control_owner, c.owner_email
    for pid in policy_ids:
        p = session.get(PolicySection, pid)
        if p and p.owner_email:
            return p.owner, p.owner_email
    title = _ROLE_DEFAULT.get(obligation.obligation_type, "Compliance Officer")
    u = session.exec(select(User).where(User.title == title)).first()
    if u:
        return f"{u.name} ({u.title})", u.id
    fallback = session.exec(select(User).where(User.role == "compliance_officer")).first()
    return (f"{fallback.name} ({fallback.title})", fallback.id) if fallback else ("Compliance", "")


def gap_due_date(circular: Circular, obligation: Obligation) -> str | None:
    """Gap due date = obligation deadline, else the circular's effective date, else None."""
    return obligation.deadline or circular.effective_date or None


def action_due_date(gap_due: str | None) -> str:
    """min(deadline - 7 days, today + 30); an already-passed deadline gets today + 14."""
    t = today()
    horizon = t.replace()  # copy
    d = parse_date(gap_due)
    from datetime import timedelta

    if d is None:
        return iso(horizon + timedelta(days=45))  # type: ignore[return-value]
    if d <= t:
        return iso(horizon + timedelta(days=14))  # type: ignore[return-value]
    return iso(min(d - timedelta(days=7), horizon + timedelta(days=30)))  # type: ignore[return-value]


def rel_days_label(date_str: str | None) -> str:
    d = days_until(date_str)
    if d is None:
        return ""
    if d < 0:
        return f"{-d} day{'s' if d != -1 else ''} overdue"
    if d == 0:
        return "due today"
    return f"in {d} day{'s' if d != 1 else ''}"


__all__ = [
    "COVERAGE_RANK",
    "SEVERITIES",
    "action_due_date",
    "add_days",
    "baseline_severity",
    "best_coverage",
    "gap_due_date",
    "implies_deadline",
    "rel_days_label",
    "resolve_owner",
    "shift_severity",
]
