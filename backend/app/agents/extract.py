"""Stage 3: extract obligations (C2). One LLM call per batch of clauses; every quote is verified in code."""
from __future__ import annotations

from sqlmodel import Session, select

from app.agents.common import progress, run_parallel, usage_total
from app.config import get_settings
from app.llm.client import LLMResult, get_llm
from app.llm.prompts import load
from app.models.schemas import ExtractOut
from app.models.tables import Circular, Clause, Obligation
from app.services import audit
from app.services.citations import cap_confidence, normalise, verify
from app.services.rules import implies_deadline
from app.services.util import iso, next_id, parse_date

PROMPT = "extract_v2"
_SKIP_REFS = ("Preamble",)


def make_batches(clauses: list[Clause], max_chars: int, max_clauses: int = 8) -> list[list[Clause]]:
    batches: list[list[Clause]] = []
    cur: list[Clause] = []
    size = 0
    for c in clauses:
        if cur and (size + len(c.text) > max_chars or len(cur) >= max_clauses):
            batches.append(cur)
            cur, size = [], 0
        cur.append(c)
        size += len(c.text)
    if cur:
        batches.append(cur)
    return batches


def _user(batch: list[Clause]) -> str:
    body = "\n".join(f'<clause id="{c.id}" ref="{c.clause_ref}" page="{c.page_start}">{c.text}</clause>' for c in batch)
    return f"{body}\n\nReturn JSON only."


def run(session: Session, circ: Circular) -> dict:
    s = get_settings()
    clauses = [c for c in session.exec(select(Clause).where(Clause.circular_id == circ.id).order_by(Clause.id)) if c.clause_ref not in _SKIP_REFS]
    by_id = {c.id: c for c in clauses}
    batches = make_batches(clauses, s.extract_batch_chars)
    system = load(PROMPT)
    llm = get_llm()
    done: list[tuple[list[Clause], LLMResult]] = []
    failed = 0
    pending, depth = batches, 0
    while pending:  # a batch whose answer was cut off / failed is split in half and retried (up to 4 levels)
        results = run_parallel(
            [(lambda b=b: llm.structured(stage="extract", prompt_version=PROMPT, system=system, user=_user(b), schema=ExtractOut)) for b in pending]
        )
        nxt: list[list[Clause]] = []
        for b, r in zip(pending, results, strict=True):
            if isinstance(r, Exception):
                if len(b) > 1 and depth < 4:
                    mid = len(b) // 2
                    nxt += [b[:mid], b[mid:]]
                else:
                    failed += 1
            else:
                done.append((b, r))
        pending, depth = nxt, depth + 1
    created: list[str] = []
    rejected = verified_n = 0
    seen: set[tuple[str, str]] = set()
    ok_results: list[LLMResult] = []
    for batch, res in done:
        ok_results.append(res)
        in_batch = {c.id: c for c in batch}
        for d in res.data.obligations:
            quote = (d.source_quote or "").strip()
            clause = in_batch.get(d.clause_id)
            ok, score = (verify(quote, clause.text) if clause else (False, 0.0))
            if not ok:  # model may have mislabelled the clause: look for the quote in the other clauses of the batch
                for c in batch:
                    ok2, sc2 = verify(quote, c.text)
                    if ok2:
                        clause, ok, score = c, True, sc2
                        break
            if clause is None:
                clause = by_id.get(d.clause_id)
            if clause is None or not quote or not d.action_required.strip():
                rejected += 1  # cannot anchor it to any real clause: do not keep it
                continue
            key = (clause.id, normalise(quote)[:80])
            if key in seen:
                continue
            seen.add(key)
            verified_n += ok
            conf = cap_confidence(d.confidence, ok)
            rationale = d.confidence_rationale or ""
            if not ok:
                rationale = ("Quote could not be found in the source clause. " + rationale).strip()
            if implies_deadline(clause.text) and "not specified" in (d.deadline_text or "").lower():
                conf = min(conf, 0.7)
                rationale = (rationale + " Clause implies a time limit that was not captured.").strip()
            dl = parse_date(d.deadline_iso)
            if dl and str(dl.year) not in clause.text:  # only accept a date that is literally in the clause
                dl = None
            oid = next_id(session, "OBL")
            session.add(
                Obligation(
                    id=oid, circular_id=circ.id, clause_id=clause.id, clause_ref=clause.clause_ref, page=clause.page_start,
                    source_quote=quote, citation_verified=ok, match_score=score, plain_summary=d.plain_summary.strip(),
                    action_required=d.action_required.strip(), applies_to=d.applies_to.strip(),
                    deadline=iso(dl), deadline_text=(d.deadline_text or "Not specified in source").strip(),
                    obligation_type=d.obligation_type, confidence=conf, confidence_rationale=rationale,
                    model=res.model, prompt_version=PROMPT,
                )
            )
            created.append(oid)
    audit.record(
        session, actor="agent:extract", action="extracted_obligations", entity_type="circular", entity_id=circ.id,
        circular_id=circ.id, model=ok_results[0].model if ok_results else "", prompt_version=PROMPT,
        after={"obligations": len(created), "citations_verified": verified_n, "rejected_unanchored": rejected, "failed_batches": failed},
        extra={"output_ids": created, "batches": len(batches), "usage": usage_total(ok_results), "cached_batches": sum(r.cached for r in ok_results)},
    )
    session.commit()
    if batches and not done:
        raise RuntimeError("All extraction batches failed (LLM unavailable?)")
    progress(session, circ, f"{len(created)} obligations extracted. {verified_n} of {len(created)} citations verified against the PDF.", 3)
    return {"created": created, "verified": verified_n, "failed_batches": failed}
