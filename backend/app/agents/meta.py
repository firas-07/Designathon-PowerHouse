"""Fill in a circular's details (regulator, reference, dates) from its first page - shown to the user to confirm."""
from __future__ import annotations

from pathlib import Path

from app.llm.client import LLMError, get_llm
from app.llm.prompts import load
from app.models.schemas import MetaOut
from app.services.ingest import read_pages


def extract_meta(pdf_path: Path) -> dict:
    pages = read_pages(pdf_path, 1, 2)
    text = "\n".join(t for _, t in pages)[:3500]
    try:
        res = get_llm().structured(stage="meta", prompt_version="meta_v1", system=load("meta_v1"), user=f"FIRST PAGES:\n{text}\n\nReturn JSON only.", schema=MetaOut)
    except LLMError:
        return {"regulator": "Other", "reference_no": "", "title": pdf_path.stem, "issue_date": "", "effective_date": "", "confidence": 0.0, "ai": False}
    d = res.data.model_dump()
    d["ai"] = True
    d["model"] = res.model
    return d
