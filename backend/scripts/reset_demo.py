"""Reset the platform to EMPTY: deletes uploaded files and evidence (and, with the server stopped, delete data/app.db too).

Run from backend/:   python scripts/reset_demo.py        STOP the server first (./stop.sh).
"""
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.config import BACKEND_DIR, get_settings


def main() -> None:
    db = get_settings().resolved_database_url.removeprefix("sqlite:///")
    for suffix in ("", "-wal", "-shm"):
        Path(db + suffix).unlink(missing_ok=True)
    for sub in ("uploads", "evidence"):
        d = BACKEND_DIR / "data" / sub
        if d.exists():
            shutil.rmtree(d)
        d.mkdir(parents=True)
        (d / ".gitkeep").touch()
    print("Database, uploads and evidence cleared.")
    if "--analyse" in sys.argv:
        import warm_cache  # noqa: PLC0415

        warm_cache.main([])


if __name__ == "__main__":
    main()
