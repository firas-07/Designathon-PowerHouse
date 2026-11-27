"""Quote verification (Golden Rule 2). The LLM's citation is never trusted: code checks it.

verify(quote, clause_text) ->
  - exact substring after normalisation            -> (True, 1.0)
  - best fuzzy window with similarity >= 0.90      -> (True, score)
  - otherwise                                      -> (False, score)
"""
from __future__ import annotations

import re
import unicodedata
from difflib import SequenceMatcher

from app.config import get_settings

_DASHES = dict.fromkeys(map(ord, "‐‑‒–—―−"), "-")
_QUOTES = {ord(c): '"' for c in "“”„«»"} | {ord(c): "'" for c in "‘’‚"}
_NO_SPACE = re.compile(r"\s+")


def normalise(s: str) -> str:
    s = unicodedata.normalize("NFKC", s or "").translate(_DASHES).translate(_QUOTES)
    s = s.replace("­", "")  # soft hyphen
    return _NO_SPACE.sub(" ", s).strip().lower()


def verify(quote: str, clause_text: str, threshold: float = 0.90) -> tuple[bool, float]:
    q, c = normalise(quote), normalise(clause_text)
    if len(q) < 12:  # too short to be a meaningful citation
        return False, 0.0
    if q in c:
        return True, 1.0
    # fuzzy: slide a window of the quote's length across the clause
    n = len(q)
    best = 0.0
    step = max(1, n // 8)
    for start in range(0, max(1, len(c) - n + 1), step):
        r = SequenceMatcher(None, q, c[start : start + n], autojunk=False).ratio()
        best = max(best, r)
        if best >= 0.99:
            break
    return best >= threshold, round(best, 3)


def cap_confidence(confidence: float, citation_verified: bool) -> float:
    """Final confidence = model score, capped by code checks."""
    conf = max(0.0, min(1.0, float(confidence)))
    if not citation_verified:
        conf = min(conf, get_settings().unverified_citation_confidence_cap)
    return round(conf, 2)


def band(conf: float) -> str:
    s = get_settings()
    if conf >= s.confidence_high_threshold:
        return "High"
    if conf >= s.confidence_low_threshold:
        return "Medium"
    return "Low"
