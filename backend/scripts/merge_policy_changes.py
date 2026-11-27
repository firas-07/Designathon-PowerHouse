"""Merge the approved policy changes of each section into one policy text.

Why: every policy change is a full rewrite of its section, so when several changes for the same section are approved, only
the last one stays in force. This script asks the LLM to combine the ORIGINAL text and ALL approved changes of a section
(using only those texts) and publishes the result as a new section version. Each merge is written to the audit trail with the
text before/after, the model, the prompt version and the PU ids used. Sections already merged are skipped.

Run from backend/:   python scripts/merge_policy_changes.py [--dry-run]
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sqlmodel import Session, select

from app.db import engine, init_db
from app.llm.client import LLMError, get_llm
from app.llm.prompts import load
from app.models.schemas import PolicyMergeOut
from app.models.tables import AuditEvent, PolicyDraft, PolicySection
from app.services import audit
from app.services.review import _bump
from app.services.util import today

PROMPT = "policy_merge_v1"


def main(dry: bool) -> None:
    init_db()
    with Session(engine) as s:
        events = list(s.exec(select(AuditEvent).order_by(AuditEvent.id)))
        merged_done = {e.entity_id for e in events if e.action == "merged_policy_changes"}
        original: dict[str, str] = {}
        for e in events:  # the first publish of a section holds its original text
            if e.action == "published_policy" and e.entity_id not in original:
                original[e.entity_id] = (json.loads(e.before or "{}")).get("text", "")
        by_sec: dict[str, list[PolicyDraft]] = {}
        for d in s.exec(select(PolicyDraft).where(PolicyDraft.review_status.in_(("approved", "edited"))).order_by(PolicyDraft.id)):
            by_sec.setdefault(d.policy_section_id, []).append(d)
        for sid, drafts in sorted(by_sec.items()):
            if len(drafts) < 2 or sid in merged_done:
                continue
            sec = s.get(PolicySection, sid)
            if sec is None:
                continue
            body = "ORIGINAL SECTION TEXT:\n" + (original.get(sid) or "(not available)") + "\n\n" + "\n\n".join(f"APPROVED CHANGE {d.id}:\n{d.proposed_text}" for d in drafts)
            try:
                res = get_llm().structured(stage="policy_merge", prompt_version=PROMPT, system=load(PROMPT), user=f"SECTION {sid} ({sec.policy_name} / {sec.heading})\n\n{body}\n\nReturn JSON only.", schema=PolicyMergeOut)
            except LLMError as err:
                print(f"{sid}: SKIPPED ({err})")
                continue
            text = res.data.merged_text.strip()
            if len(text) < max(len(d.proposed_text) for d in drafts) * 0.8:
                print(f"{sid}: SKIPPED (merged text shorter than its inputs, not published)")
                continue
            print(f"{sid}: {len(drafts)} changes -> {len(text)} chars" + (" (dry run)" if dry else ""))
            if dry:
                continue
            before = {"text": sec.text, "version": sec.version}
            sec.text, sec.version, sec.approved_date, sec.status = text, _bump(sec.version), today().isoformat(), "Published"
            s.add(sec)
            audit.record(
                s, actor="system:policy-merge", actor_name="Policy merge (combines approved changes)", action="merged_policy_changes", entity_type="policy", entity_id=sid,
                before=before, after={"text": text, "version": sec.version}, model=res.model, prompt_version=PROMPT, extra={"drafts": [d.id for d in drafts]},
            )
            s.commit()


if __name__ == "__main__":
    main("--dry-run" in sys.argv)
