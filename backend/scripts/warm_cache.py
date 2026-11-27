"""Analyse every registered circular that has not been analysed yet. RESUMABLE and cheap to repeat:
every LLM answer is cached on disk (backend/data/cache), so re-running replays finished work for free.

Run from backend/:   python scripts/warm_cache.py            # all circulars
                     python scripts/warm_cache.py CIR-004    # one circular
Stops cleanly if the AI's daily free quota is used up; just run it again later (or after adding credits).
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sqlmodel import Session, select

from app.agents import pipeline
from app.db import engine, init_db
from app.models.tables import Circular
from app.services import seed


def main(only: list[str]) -> int:
    init_db()
    with Session(engine) as s:
        seed.seed_reference_data(s)
        ids = [c.id for c in s.exec(select(Circular).order_by(Circular.id)) if (not only or c.id in only)]
    failures = 0
    for cid in ids:
        with Session(engine) as s:
            c = s.get(Circular, cid)
            if c.status == "analysed" and not only:
                print(f"{cid} already analysed - skipping")
                continue
            print(f"{cid} {c.regulator} {c.title[:60]} ...", flush=True)
        pipeline.run_pipeline(cid, force=True)
        with Session(engine) as s:
            c = s.get(Circular, cid)
            print(f"   -> {c.status} {c.error[:160]}")
            if c.status == "error":
                failures += 1
                if "quota" in c.error.lower():
                    print("\nAI daily quota is used up. Add credits on OpenRouter or run this script again after 00:00 UTC.")
                    return 2
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
