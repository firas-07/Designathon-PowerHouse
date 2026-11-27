"""Pre-flight check. Run from backend/:  python scripts/check_env.py

Checks: .env loaded, LLM key present, LLM reachable + returns JSON,
SQLite writable, pdfplumber importable, demo data folders present.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

OK, FAIL, WARN = "\033[32mPASS\033[0m", "\033[31mFAIL\033[0m", "\033[33mWARN\033[0m"
failures = 0


def report(status: str, name: str, detail: str = "") -> None:
    global failures
    if status == FAIL:
        failures += 1
    print(f"[{status}] {name}{' – ' + detail if detail else ''}")


from app.config import BACKEND_DIR, REPO_ROOT, get_settings

s = get_settings()

env_file = REPO_ROOT / ".env"
report(OK if env_file.exists() else FAIL, ".env file", str(env_file) if env_file.exists() else "copy .env.example to .env")
report(OK if s.api_key_list else FAIL, f"LLM_API_KEYS set ({len(s.api_key_list)} key(s))")
report(OK, "LLM config", f"{s.llm_base_url} · {s.llm_model} · mode={s.llm_mode} · fallbacks={s.model_list[1:]}")

try:
    from app.llm.client import LLMError, get_llm

    r = get_llm().ping()
    report(OK if r["ok"] else WARN, "LLM live call", f"{r['latency_ms']} ms · json_mode={r['json_mode']}")
except LLMError as e:
    report(FAIL, "LLM live call", str(e))
except Exception as e:  # noqa: BLE001
    report(FAIL, "LLM live call", f"{type(e).__name__}: {e}")

try:
    from sqlalchemy import text

    from app.db import engine, init_db

    init_db()
    with engine.connect() as c:
        c.execute(text("select 1"))
    report(OK, "SQLite", s.resolved_database_url)
except Exception as e:  # noqa: BLE001
    report(FAIL, "SQLite", str(e))

try:
    import pdfplumber  # noqa: F401

    report(OK, "pdfplumber import")
except ImportError as e:
    report(FAIL, "pdfplumber import", str(e))

data = BACKEND_DIR / "data"
pdfs = list((data / "circulars").glob("*.pdf"))
report(OK if len(pdfs) >= 3 else WARN, "Circular PDFs", f"{len(pdfs)} found (need 3–5) in data/circulars/")
report(OK if (data / "policies" / "handbook.md").exists() else WARN, "Policy handbook", "data/policies/handbook.md")
report(OK if (data / "controls" / "control_register.csv").exists() else WARN, "Control register", "data/controls/control_register.csv")

print("\nAll required checks passed." if failures == 0 else f"\n{failures} required check(s) failed.")
sys.exit(1 if failures else 0)
