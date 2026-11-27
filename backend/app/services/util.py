"""Small shared helpers: JSON text columns, ID generation, date maths."""
from __future__ import annotations

import json
import re
from datetime import date, datetime, timedelta
from typing import Any

from sqlmodel import Session

from app.models.tables import Counter


def jdump(obj: Any) -> str:
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, default=str)


def jload(text: str | None, default: Any = None) -> Any:
    if not text:
        return default
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        return default


def next_id(session: Session, prefix: str, width: int = 3) -> str:
    """PREFIX-NNN, incrementing inside the caller's transaction."""
    row = session.get(Counter, prefix)
    if row is None:
        row = Counter(name=prefix, value=0)
    row.value += 1
    session.add(row)
    session.flush()
    return f"{prefix}-{row.value:0{width}d}"


def today() -> date:
    return date.today()


def parse_date(s: str | None) -> date | None:
    if not s:
        return None
    s = s.strip()
    for fmt in ("%Y-%m-%d", "%d %B %Y", "%B %d, %Y", "%d %b %Y", "%d.%m.%Y", "%d-%m-%Y", "%d/%m/%Y"):
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            continue
    m = re.search(r"(\d{4})-(\d{2})-(\d{2})", s)
    if m:
        try:
            return date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
        except ValueError:
            return None
    return None


def iso(d: date | None) -> str | None:
    return d.isoformat() if d else None


def days_until(s: str | None) -> int | None:
    d = parse_date(s)
    return (d - today()).days if d else None


def add_days(s: str | None, n: int) -> str | None:
    d = parse_date(s)
    return iso(d + timedelta(days=n)) if d else None
