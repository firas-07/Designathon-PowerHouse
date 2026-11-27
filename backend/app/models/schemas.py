"""Pydantic schemas for LLM outputs. Flat and small on purpose (open models follow flat schemas better).
Enums use Literal. Must match docs/ARCHITECTURE.md.
"""
from typing import Literal

from pydantic import BaseModel, Field

ObligationType = Literal[
    "reporting", "governance", "technical_control", "data_protection", "customer_facing", "record_keeping", "other"
]


class MetaOut(BaseModel):
    regulator: str = Field(description="RBI, SEBI, IRDAI, MeitY or Other")
    reference_no: str = ""
    title: str = ""
    issue_date: str = Field(default="", description="ISO date YYYY-MM-DD if printed, else empty")
    effective_date: str = Field(default="", description="ISO date YYYY-MM-DD if printed, else empty")
    confidence: float = 0.5


class ApplicabilityOut(BaseModel):
    applies: bool
    reason: str
    confidence: float
    confidence_rationale: str = ""


class ObligationDraft(BaseModel):
    clause_id: str
    source_quote: str
    plain_summary: str
    action_required: str
    applies_to: str = ""
    deadline_text: str = "Not specified in source"
    deadline_iso: str | None = None
    obligation_type: ObligationType = "other"
    confidence: float
    confidence_rationale: str = ""


class ExtractOut(BaseModel):
    obligations: list[ObligationDraft]


class MatchDraft(BaseModel):
    target_id: str
    coverage: Literal["full", "partial", "none"]
    rationale: str
    confidence: float
    outdated: bool = False


class ObligationMapDraft(BaseModel):
    obligation_id: str
    matches: list[MatchDraft] = []
    overall_coverage: Literal["full", "partial", "none"]
    overall_rationale: str = ""


class MapOut(BaseModel):
    results: list[ObligationMapDraft]


class DraftOut(BaseModel):
    severity_adjust: int = Field(default=0, description="-1, 0 or 1")
    severity_rationale: str = ""
    gap_reason: str
    action_title: str
    action_description: str
    policy_section_id: str | None = None
    proposed_text: str | None = None
    change_summary: str = ""
    confidence: float
    confidence_rationale: str = ""


class SummaryOut(BaseModel):
    summary: str
    relied_on_obligation_ids: list[str] = []


class QAOut(BaseModel):
    answerable: bool
    answer: str = ""
    policy_section_ids: list[str] = []
    confidence: float = 0.0


class PolicyMergeOut(BaseModel):
    merged_text: str
