"""Shared helpers for agent stages."""
from __future__ import annotations

import logging
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from typing import Any, TypeVar

from sqlmodel import Session

from app.config import get_settings
from app.models.tables import Circular, ts
from app.services.util import jdump, jload

log = logging.getLogger(__name__)
T = TypeVar("T")


def run_parallel(jobs: list[Callable[[], T]]) -> list[T | Exception]:
    """Run LLM calls in a small thread pool. Exceptions are returned, not raised (one bad batch must not kill the run)."""
    workers = max(1, get_settings().pipeline_workers)

    def safe(fn: Callable[[], T]) -> T | Exception:
        try:
            return fn()
        except Exception as e:  # noqa: BLE001
            log.warning("LLM job failed: %s", e)
            return e

    with ThreadPoolExecutor(max_workers=workers) as ex:
        return list(ex.map(safe, jobs))


def progress(session: Session, circ: Circular, text: str, step: int | None = None) -> None:
    """Append a line to the circular's progress log and commit so pollers see it immediately."""
    log_ = jload(circ.progress_log, [])
    log_.append({"t": ts()[11:19], "text": text})
    circ.progress_log = jdump(log_)
    if step is not None:
        circ.progress_step = step
    session.add(circ)
    session.commit()


def usage_total(results: list[Any]) -> dict[str, int]:
    tot: dict[str, int] = {}
    for r in results:
        u = getattr(r, "usage", None)
        if isinstance(u, dict):
            for k in ("prompt_tokens", "completion_tokens", "total_tokens"):
                tot[k] = tot.get(k, 0) + int(u.get(k, 0) or 0)
    return tot
