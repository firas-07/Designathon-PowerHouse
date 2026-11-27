"""Ask Hexa Guard (B1): answers ONLY from approved (Published) policy sections. Code validates the cited ids."""
from __future__ import annotations

import re

from sqlmodel import Session, select

from app.llm.client import LLMError, get_llm
from app.llm.prompts import load
from app.models.schemas import QAOut
from app.models.tables import PolicySection
from app.services import audit

_STOP = set("a an the of to in on for and or is are do does can i we you our my what how when why which who must should may with from by at as be it this that about policy policies".split())  # noqa: SIM905


def _stem(w: str) -> str:
    for suf, rep in (("ies", "y"), ("ing", ""), ("ed", ""), ("es", ""), ("s", "")):
        if w.endswith(suf) and len(w) - len(suf) >= 3:
            return w[: len(w) - len(suf)] + rep
    return w


def _tokens(t: str) -> set[str]:
    return {_stem(w) for w in re.findall(r"[a-z0-9]+", t.lower()) if len(w) > 2 and w not in _STOP}


def _q_for(s: PolicySection) -> str:
    h = s.heading.strip()
    return f"What does our {s.policy_name} say about “{h}”?" if h else f"What does {s.policy_name} cover?"


def published(session: Session) -> list[PolicySection]:
    return list(session.exec(select(PolicySection).where(PolicySection.status == "Published").order_by(PolicySection.id)))


def suggestions(session: Session, limit: int = 6) -> list[dict]:
    """Starter questions built from the approved policies in the DB (no AI call): one per policy, spread across policies."""
    seen: set[str] = set()
    out: list[dict] = []
    for s in published(session):
        if s.policy_id in seen:
            continue
        seen.add(s.policy_id)
        out.append({"question": _q_for(s), "section_id": s.id, "policy": s.policy_name})
    return out[:limit]


def related(secs: list[PolicySection], cited: list[str], question: str = "", limit: int = 3) -> list[dict]:
    """Follow-up questions from the DB: other sections of the cited policies, or (no answer) the sections closest to the question."""
    by_id = {s.id: s for s in secs}
    cited_policies = {by_id[i].policy_id for i in cited if i in by_id}
    if cited_policies:
        pool = [s for s in secs if s.policy_id in cited_policies and s.id not in cited]
    else:
        q = _tokens(question)
        scored = sorted(((len(q & _tokens(f"{s.heading} {s.policy_name} {s.text}")), s) for s in secs), key=lambda x: -x[0])
        pool = [s for n, s in scored if n > 0]
    return [{"question": _q_for(s), "section_id": s.id, "policy": s.policy_name} for s in pool[:limit]]


FALLBACK = "I can't find an approved policy covering this, so please ask Compliance."


def ask(session: Session, question: str, user_email: str, user_name: str) -> dict:
    secs = published(session)
    by_id = {s.id: s for s in secs}
    ctx = "\n".join(f'<policy id="{s.id}" policy="{s.policy_name}" heading="{s.heading}" approved="{s.approved_date}">{s.text}</policy>' for s in secs)
    user = f"APPROVED POLICY SECTIONS:\n{ctx}\n\nQUESTION: {question}\n\nReturn JSON only."
    out = {"answerable": False, "answer": FALLBACK, "sources": [], "model": ""}
    try:
        res = get_llm().structured(stage="qa", prompt_version="qa_v1", system=load("qa_v1"), user=user, schema=QAOut)
        ids = [i for i in res.data.policy_section_ids if i in by_id]
        if res.data.answerable and ids and res.data.answer.strip():
            out = {
                "answerable": True, "answer": res.data.answer.strip(), "model": res.model,
                "sources": [{"id": i, "name": by_id[i].policy_name, "heading": by_id[i].heading, "approved": by_id[i].approved_date, "excerpt": by_id[i].text[:320]} for i in ids],
            }
        else:
            out["model"] = res.model
    except LLMError:
        out["answer"] = "Ask Hexa Guard is unavailable right now. Please try again, or contact Compliance."
        out["error"] = True
    out["related"] = related(secs, [x["id"] for x in out["sources"]], question)
    audit.record(
        session, actor=f"user:{user_email}", actor_name=user_name, action="asked_policy_question", entity_type="qa", entity_id="",
        prompt_version="qa_v1", model=out.get("model", ""), after={"question": question[:300], "answerable": out["answerable"], "sources": [s["id"] for s in out["sources"]]},
    )
    session.commit()
    return out
