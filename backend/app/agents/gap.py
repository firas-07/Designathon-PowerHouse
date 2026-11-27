"""Stage 5: gap analysis (C4). Rule-based (no LLM): gap exists unless a policy fully covers the obligation.
Severity is the rubric baseline; the draft stage may move it by one level with a written reason."""
from __future__ import annotations

from sqlmodel import Session, select

from app.agents.common import progress
from app.agents.mapping import effective_coverage
from app.models.tables import Circular, Control, Gap, Obligation
from app.services import audit
from app.services.rules import baseline_severity, gap_due_date, resolve_owner, shift_severity
from app.services.util import next_id

PROMPT = "rules_v2"  # deterministic rules, versioned like a prompt for the audit log


def run(session: Session, circ: Circular) -> dict:
    obs = list(session.exec(select(Obligation).where(Obligation.circular_id == circ.id).order_by(Obligation.id)))
    created: list[str] = []
    covered = 0
    for ob in obs:
        cov, maps = effective_coverage(session, ob.id)
        if not maps:  # mapping failed for this obligation: do not guess - leave it for the officer
            continue
        outdated = any(m.outdated for m in maps if m.target_type == "policy")
        if cov == "full" and not outdated:
            covered += 1
            continue
        gap_type = "outdated" if outdated else ("missing" if cov == "none" else "partial")
        sev, why = baseline_severity(gap_type, ob.obligation_type, gap_due_date(circ, ob))
        real = [m for m in maps if m.target_type in ("policy", "control")]
        failing = [m.target_id for m in real if m.target_type == "control" and (session.get(Control, m.target_id) or Control(control_id="", control_name="")).test_result.lower().startswith("fail")]
        if failing and gap_type != "missing":
            sev, why = shift_severity(sev, 1), f"{why} Raised one level because control {', '.join(failing)} failed its last test."
        policies = [m.target_id for m in real if m.target_type == "policy"]
        controls = [m.target_id for m in real if m.target_type == "control"]
        owner, email = resolve_owner(session, ob, controls, policies)
        conf = ob.confidence
        if real:
            conf = min(conf, sum(m.confidence for m in real) / len(real))
        best = real[0].rationale if real else (maps[0].rationale if maps else "")
        gid = next_id(session, "GAP")
        session.add(
            Gap(
                id=gid, obligation_id=ob.id, circular_id=circ.id, gap_type=gap_type, severity=sev, severity_rationale=why,
                reason=best, policy_ref=" · ".join(policies + controls) or "—", owner=owner, owner_email=email,
                due_date=gap_due_date(circ, ob), confidence=round(conf, 2),
                confidence_rationale=ob.confidence_rationale, model="", prompt_version=PROMPT,
            )
        )
        created.append(gid)
    audit.record(
        session, actor="agent:gap", action="flagged_gaps", entity_type="circular", entity_id=circ.id, circular_id=circ.id,
        prompt_version=PROMPT, after={"gaps": len(created), "fully_covered": covered},
        extra={"output_ids": created},
    )
    session.commit()
    sev = {"critical": 0, "high": 0, "medium": 0, "low": 0}
    for g in session.exec(select(Gap).where(Gap.circular_id == circ.id)):
        sev[g.severity] += 1
    progress(
        session, circ,
        f"{len(created)} gaps found: {sev['critical']} Critical, {sev['high']} High, {sev['medium']} Medium, {sev['low']} Low. {covered} obligations already fully covered.",
        5,
    )
    return {"gaps": len(created), "covered": covered}
