"""Circulars: list, upload (ingest + AI-filled details), analyse, detail, PDF."""
from __future__ import annotations

import shutil
import threading
from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel
from sqlmodel import Session, select

from app.agents import meta as meta_agent
from app.agents import pipeline
from app.api import serializers as S
from app.api.deps import actor, require
from app.config import get_settings
from app.db import get_session
from app.models.tables import ActionItem, Circular, Clause, Evidence, Gap, Mapping, Obligation, PolicyDraft, Review, User
from app.services import audit, seed
from app.services.errors import ApiError
from app.services.ingest import read_pages
from app.services.util import jload

router = APIRouter(prefix="/api/circulars", tags=["circulars"])
UPLOADS = get_settings().runtime_dir / "uploads"
EVIDENCE_DIR = get_settings().runtime_dir / "evidence"
MAX_UPLOAD_MB = 50
MAX_PAGES_UPLOAD = 40  # keep the demo fast and within free LLM quotas


@router.get("")
def list_circulars(session: Session = Depends(get_session), _: User = Depends(require("compliance_officer", "admin"))):
    return [S.circular_row(session, c) for c in session.exec(select(Circular).order_by(Circular.id))]


@router.get("/samples")
def samples(session: Session = Depends(get_session), _: User = Depends(require("compliance_officer", "admin"))):
    have = {c.file_name: c.id for c in session.exec(select(Circular))}
    return [{"file_name": s["file_name"], "regulator": s["regulator"], "title": s["title"], "reference_no": s["reference_no"], "registered_as": have.get(s["file_name"])} for s in seed.sample_circular_files()]


@router.post("/upload")
async def upload(file: UploadFile = File(...), session: Session = Depends(get_session), user: User = Depends(require("compliance_officer"))):
    name = Path(file.filename or "upload.pdf").name
    if not name.lower().endswith(".pdf"):
        raise ApiError(400, "Please upload a PDF file.")
    UPLOADS.mkdir(parents=True, exist_ok=True)
    dest = UPLOADS / name
    n = 1
    while dest.exists():
        dest = UPLOADS / f"{Path(name).stem}_{n}{Path(name).suffix}"
        n += 1
    size = 0
    with dest.open("wb") as f:
        while chunk := await file.read(1 << 20):
            size += len(chunk)
            if size > MAX_UPLOAD_MB << 20:
                f.close()
                dest.unlink(missing_ok=True)
                raise ApiError(413, f"File is larger than {MAX_UPLOAD_MB} MB.")
            f.write(chunk)
    if dest.read_bytes()[:5] != b"%PDF-":
        dest.unlink(missing_ok=True)
        raise ApiError(400, "That file is not a valid PDF.")
    try:
        import pdfplumber

        with pdfplumber.open(dest) as pdf:
            pages = len(pdf.pages)
        text_ok = bool("".join(t for _, t in read_pages(dest, 1, min(3, pages))).strip())
    except Exception as e:
        dest.unlink(missing_ok=True)
        raise ApiError(400, "Could not read this PDF.") from e
    if not text_ok:
        dest.unlink(missing_ok=True)
        raise ApiError(400, "This PDF has no text layer (scanned image). OCR is not supported in this demo.")
    suggested = meta_agent.extract_meta(dest)
    meta = {
        "regulator": suggested.get("regulator") or "Other", "reference_no": suggested.get("reference_no", ""), "title": suggested.get("title") or dest.stem,
        "issue_date": suggested.get("issue_date", ""), "effective_date": suggested.get("effective_date") or None, "page_start": 1,
        "page_end": min(pages, MAX_PAGES_UPLOAD), "ref_style": "para",
        "note": f"Uploaded file. Pages 1-{min(pages, MAX_PAGES_UPLOAD)} of {pages} ingested." if pages > MAX_PAGES_UPLOAD else f"Uploaded file, {pages} pages.",
    }
    circ = seed.register_circular(session, dest, meta, **actor(user))
    row = S.circular_row(session, circ)
    row["pages_total"] = pages
    row["file_size"] = size
    row["suggested"] = {"ai": suggested.get("ai", False), "confidence": suggested.get("confidence", 0.0)}
    return row


@router.post("/register-sample")
def register_sample(body: dict, session: Session = Depends(get_session), user: User = Depends(require("compliance_officer"))):
    fname = body.get("file_name", "")
    existing = session.exec(select(Circular).where(Circular.file_name == fname)).first()
    if existing:
        return S.circular_row(session, existing)
    for s in seed.sample_circular_files():
        if s["file_name"] == fname:
            pdf = seed.DATA / "circulars" / fname
            return S.circular_row(session, seed.register_circular(session, pdf, s, **actor(user)))
    raise ApiError(404, "Unknown sample circular")


class CircularPatch(BaseModel):
    regulator: str | None = None
    reference_no: str | None = None
    title: str | None = None
    issue_date: str | None = None
    effective_date: str | None = None


@router.patch("/{cid}")
def patch_circular(cid: str, body: CircularPatch, session: Session = Depends(get_session), user: User = Depends(require("compliance_officer"))):
    c = session.get(Circular, cid)
    if not c:
        raise ApiError(404, "Circular not found")
    before, after = {}, {}
    for k, v in body.model_dump(exclude_none=True).items():
        if getattr(c, k) != (v or None if k == "effective_date" else v):
            before[k], after[k] = getattr(c, k), v
            setattr(c, k, v or None if k == "effective_date" else v)
    if after:
        session.add(c)
        audit.record(session, action="edited_circular_details", entity_type="circular", entity_id=c.id, circular_id=c.id, before=before, after=after, **actor(user))
        session.commit()
    return S.circular_row(session, c)


@router.post("/{cid}/analyse")
def analyse(cid: str, force: bool = False, session: Session = Depends(get_session), user: User = Depends(require("compliance_officer"))):
    c = session.get(Circular, cid)
    if not c:
        raise ApiError(404, "Circular not found")
    if pipeline.is_running(cid) or c.status == "processing" and pipeline.is_running(cid):
        raise ApiError(409, "Analysis is already running for this circular.")
    reviewed = len([o for o in session.exec(select(Obligation).where(Obligation.circular_id == cid)) if o.review_status != "pending_review"])
    if reviewed:
        raise ApiError(409, f"{reviewed} findings from this circular were already reviewed by a person. Re-analysing would discard them, so it is blocked.")
    audit.record(session, action="started_analysis", entity_type="circular", entity_id=cid, circular_id=cid, after={"force": force}, **actor(user))
    c.status, c.progress_step, c.progress_log, c.error = "processing", 1, "[]", ""
    session.add(c)
    session.commit()
    threading.Thread(target=pipeline.run_pipeline, args=(cid, force), daemon=True, name=f"pipeline-{cid}").start()
    return S.circular_row(session, c)


@router.get("/{cid}")
def circular_detail(cid: str, session: Session = Depends(get_session), _: User = Depends(require("compliance_officer", "admin"))):
    c = session.get(Circular, cid)
    if not c:
        raise ApiError(404, "Circular not found")
    row = S.circular_row(session, c)
    row["plain_summary"] = c.plain_summary
    row["summary_obligation_ids"] = jload(c.summary_clause_ids, [])
    row["progress_log"] = jload(c.progress_log, [])
    row["running"] = pipeline.is_running(cid)
    obs = session.exec(select(Obligation).where(Obligation.circular_id == cid).order_by(Obligation.id)).all()
    row["obligation_list"] = [S.obligation(session, o, c) for o in obs]
    clauses = session.exec(select(Clause).where(Clause.circular_id == cid).order_by(Clause.id)).all()
    row["clause_count"] = len(clauses)
    return row


@router.get("/{cid}/progress")
def progress(cid: str, session: Session = Depends(get_session)):
    c = session.get(Circular, cid)
    if not c:
        raise ApiError(404, "Circular not found")
    return {"id": c.id, "status": c.status, "step": c.progress_step, "log": jload(c.progress_log, []), "error": c.error, "applies": c.applies, "running": pipeline.is_running(cid)}


@router.get("/{cid}/clauses")
def clauses(cid: str, session: Session = Depends(get_session), _: User = Depends(require("compliance_officer", "admin"))):
    return [{"id": c.id, "clause_ref": c.clause_ref, "page_start": c.page_start, "page_end": c.page_end, "text": c.text} for c in session.exec(select(Clause).where(Clause.circular_id == cid).order_by(Clause.id))]


@router.get("/{cid}/pdf")
def pdf(cid: str, session: Session = Depends(get_session)):
    c = session.get(Circular, cid)
    if not c:
        raise HTTPException(404, "Circular not found")
    for base in (seed.DATA / "circulars", UPLOADS):
        p = base / c.file_name
        if p.exists():
            return FileResponse(p, media_type="application/pdf", filename=c.file_name, content_disposition_type="inline")
    raise HTTPException(404, "PDF file is missing on the server")


__all__ = ["router", "shutil"]


@router.delete("/{cid}")
def delete_circular(cid: str, session: Session = Depends(get_session), user: User = Depends(require("compliance_officer"))):
    """Remove a circular and everything derived from it (clauses, obligations, mappings, gaps, actions, evidence, drafts, reviews).
    Policies that were already published from approved changes stay as they are. The audit trail keeps a record of the deletion."""
    c = session.get(Circular, cid)
    if not c:
        raise ApiError(404, "Circular not found")
    if pipeline.is_running(cid):
        raise ApiError(409, "This circular is being analysed right now. Wait for it to finish, then delete it.")
    obl_ids = [o.id for o in session.exec(select(Obligation).where(Obligation.circular_id == cid))]
    gap_ids = [g.id for g in session.exec(select(Gap).where(Gap.circular_id == cid))]
    acts = list(session.exec(select(ActionItem).where(ActionItem.gap_id.in_(gap_ids)))) if gap_ids else []
    act_ids = [a.id for a in acts]
    drafts = list(session.exec(select(PolicyDraft).where(PolicyDraft.gap_id.in_(gap_ids)))) if gap_ids else []
    counts = {"obligations": len(obl_ids), "gaps": len(gap_ids), "actions": len(act_ids), "policy_changes": len(drafts)}
    review_ids = set(obl_ids) | set(gap_ids) | {d.id for d in drafts}
    for rows in (
        (list(session.exec(select(Evidence).where(Evidence.action_id.in_(act_ids)))) if act_ids else []),
        (drafts),
        (acts),
        ([r for r in session.exec(select(Review)) if r.entity_id in review_ids]),
        (list(session.exec(select(Mapping).where(Mapping.obligation_id.in_(obl_ids)))) if obl_ids else []),
        (list(session.exec(select(Gap).where(Gap.circular_id == cid)))),
        (list(session.exec(select(Obligation).where(Obligation.circular_id == cid)))),
        (list(session.exec(select(Clause).where(Clause.circular_id == cid)))),
    ):
        for row in rows:
            session.delete(row)
        session.flush()
    for aid in act_ids:
        shutil.rmtree(EVIDENCE_DIR / aid, ignore_errors=True)
    f = UPLOADS / c.file_name
    shared = session.exec(select(Circular).where(Circular.file_name == c.file_name, Circular.id != cid)).first()
    if f.exists() and not shared:  # only files the user uploaded live here; bundled sample PDFs are never touched
        f.unlink()
    title = c.title
    session.delete(c)
    audit.record(session, action="deleted_circular", entity_type="circular", entity_id=cid, circular_id=cid, before={"title": title, "file": c.file_name}, after={"deleted": counts}, **actor(user))
    session.commit()
    return {"deleted": cid, **counts}
