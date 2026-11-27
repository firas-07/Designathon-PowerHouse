"""PDF -> page-aware text -> Clauses. No LLM involved (Golden Rule 1: citations are anchored in code).

clause_ref is the numbering AS PRINTED ("Para 5.3", "Section 8(6)"); we never renumber.
Page numbers are PDF page numbers (1-based), shown in the UI as "PDF p.N".
"""
from __future__ import annotations

import hashlib
import re
from collections import Counter as Cnt
from dataclasses import dataclass
from pathlib import Path

import pdfplumber

_PAGE_FOOTER = re.compile(r"^\s*(page\s+\d+\s+of\s+\d+.*|\d+\s*$|version\s*\d+(\.\d+)*\s*)$", re.IGNORECASE)
_PARA_START = re.compile(r"^(\d{1,2}(?:\.\d{1,2}){0,3})[.)]?\s+(?=[A-Z(“\"'])")
# Gazette layout puts a margin note before the number: "Notice. 5. (1) Every request ..."
_SECTION_START = re.compile(r"^(?:.{0,50}?\s)?(\d{1,2})\.\s+(?=[A-Z(\u201c\"'])")
_SUBSECTION_START = re.compile(r"^\((\d{1,2})\)\s+")
_SUBITEM = re.compile(r"^(?:\(?([a-z]{1,3}|[ivx]{1,4})\)|(\u2022))\s+")
MAX_CLAUSE_CHARS = 1800
MIN_CLAUSE_CHARS = 50


@dataclass
class RawClause:
    ref: str
    page_start: int
    page_end: int
    text: str


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _clean_lines(pages: list[tuple[int, str]]) -> list[tuple[int, str]]:
    """Drop running headers/footers, page numbers and non-Latin garbage lines."""
    counts: Cnt[str] = Cnt()
    for _, text in pages:
        for line in {ln.strip() for ln in text.splitlines()}:
            if 0 < len(line) < 70:
                counts[line] += 1
    repeated = {ln for ln, c in counts.items() if c >= max(3, int(len(pages) * 0.5))}
    out: list[tuple[int, str]] = []
    for pno, text in pages:
        for raw in text.splitlines():
            line = raw.strip()
            line = line.replace("\uf0b7", "\u2022 ").replace("\uf0a7", "\u2022 ").replace("\u25aa", "\u2022 ")
            line = line.strip()
            if not line or line in repeated or _PAGE_FOOTER.match(line) or re.search(r"\.{6,}", line):
                continue
            ascii_ratio = sum(ch.isascii() for ch in line) / len(line)
            if ascii_ratio < 0.8:  # Hindi/mojibake lines from bilingual gazette headers
                continue
            out.append((pno, line))
    return out


def read_pages(pdf_path: Path, page_start: int, page_end: int) -> list[tuple[int, str]]:
    pages: list[tuple[int, str]] = []
    with pdfplumber.open(pdf_path) as pdf:
        last = min(page_end or len(pdf.pages), len(pdf.pages))
        for i in range(max(1, page_start) - 1, last):
            pages.append((i + 1, pdf.pages[i].extract_text() or ""))
    return pages


def _join(lines: list[str]) -> str:
    text = " ".join(lines)
    return re.sub(r"\s+", " ", text).strip()


def _split_long(ref: str, p1: int, p2: int, lines: list[tuple[int, str]]) -> list[RawClause]:
    """Split an over-long clause at sub-item markers (a), (b), (i) ... keeping the lead-in as its own piece."""
    pieces: list[tuple[str | None, list[tuple[int, str]]]] = [(None, [])]
    for pno, ln in lines:
        m = _SUBITEM.match(ln)
        if m:
            marker = m.group(1) or f"bullet {sum(1 for mk, _ in pieces if mk and mk.startswith('bullet')) + 1}"
            if pieces[-1][1]:
                pieces.append((marker, [(pno, ln)]))
            else:
                pieces[-1] = (marker, [(pno, ln)])
        else:
            pieces[-1][1].append((pno, ln))
    out: list[RawClause] = []
    buf_marker: str | None = None
    buf: list[tuple[int, str]] = []

    def flush() -> None:
        nonlocal buf, buf_marker
        if not buf:
            return
        text = _join([ln for _, ln in buf])
        if len(text) >= MIN_CLAUSE_CHARS:
            r = ref if buf_marker is None else (f"{ref} ({buf_marker})" if buf_marker.startswith("bullet") else f"{ref}({buf_marker})")
            out.append(RawClause(r, buf[0][0], buf[-1][0], text))
        buf, buf_marker = [], None

    for marker, ls in pieces:
        cur_len = sum(len(ln) for _, ln in buf)
        add_len = sum(len(ln) for _, ln in ls)
        if buf and cur_len + add_len > MAX_CLAUSE_CHARS:
            flush()
        if not buf:
            buf_marker = marker
        buf.extend(ls)
    flush()
    return out or [RawClause(ref, p1, p2, _join([ln for _, ln in lines]))]


def split_clauses(lines: list[tuple[int, str]], ref_style: str = "para") -> list[RawClause]:
    """Walk the cleaned lines; start a new clause at each top-level number (and at (n) for Acts)."""
    label = "Rule" if ref_style == "rule" else "Section"
    groups: list[tuple[str, list[tuple[int, str]]]] = []
    cur_ref = "Preamble"
    cur_sec: str | None = None
    cur: list[tuple[int, str]] = []

    def push() -> None:
        nonlocal cur
        if cur:
            groups.append((cur_ref, cur))
        cur = []

    for pno, ln in lines:
        new_ref = None
        if ref_style in ("section", "rule"):
            m = _SECTION_START.match(ln)
            nxt = int(m.group(1)) if m else 0
            # section numbers only ever ascend by 1-2; this rejects "... under section 6. The ..." mid-sentence
            if m and m.start(1) <= 50 and ((cur_sec is None and nxt <= 3) or (cur_sec is not None and int(cur_sec) < nxt <= int(cur_sec) + 2)):
                cur_sec = m.group(1)
                new_ref = f"{label} {cur_sec}"
                # "8. (1) A Data Fiduciary..." -> Section 8(1)   (offsets are relative to the ORIGINAL line)
                m2 = _SUBSECTION_START.match(ln[m.end():])
                if m2:
                    new_ref = f"{label} {cur_sec}({m2.group(1)})"
                ln = ln[m.start(1):]  # then drop the margin-note prefix ("Notice. 5. (1) ..." -> "5. (1) ...")
            elif cur_sec:
                m2 = _SUBSECTION_START.match(ln)
                if m2:
                    new_ref = f"{label} {cur_sec}({m2.group(1)})"
        else:
            m = _PARA_START.match(ln)
            if m and not ln.lower().startswith(("chapter", "annex")):
                new_ref = f"Para {m.group(1)}"
        if new_ref:
            push()
            cur_ref = new_ref
        cur.append((pno, ln))
    push()

    clauses: list[RawClause] = []
    seen: Cnt[str] = Cnt()
    for ref, ls in groups:
        if ref == "Preamble" and ref_style in ("section", "rule"):
            continue  # gazette masthead (mojibake), not law text
        text = _join([ln for _, ln in ls])
        if len(text) < MIN_CLAUSE_CHARS:
            continue
        parts = _split_long(ref, ls[0][0], ls[-1][0], ls) if len(text) > MAX_CLAUSE_CHARS else [RawClause(ref, ls[0][0], ls[-1][0], text)]
        for p in parts:
            seen[p.ref] += 1
            if seen[p.ref] > 1:  # duplicate numbering (e.g. table rows): keep distinct but traceable
                p.ref = f"{p.ref} [{seen[p.ref]}]"
            clauses.append(p)
    return clauses


def ingest_pdf(pdf_path: Path, page_start: int = 1, page_end: int = 0, ref_style: str = "para") -> list[RawClause]:
    pages = read_pages(pdf_path, page_start, page_end)
    return split_clauses(_clean_lines(pages), ref_style)
