"""Versioned prompt files live in app/prompts/<name>.md and are NEVER edited after a run used them
(create <stage>_v<N+1>.md instead). The file stem is the prompt_version stored in the audit log."""
from functools import lru_cache
from pathlib import Path

PROMPT_DIR = Path(__file__).resolve().parent.parent / "prompts"


@lru_cache
def load(name: str) -> str:
    return (PROMPT_DIR / f"{name}.md").read_text(encoding="utf-8").strip()
