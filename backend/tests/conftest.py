import os
import sys
from pathlib import Path

# Tests never hit the real LLM or the real DB.
os.environ["DATABASE_URL"] = "sqlite:///./data/test.db"
os.environ["LLM_MODE"] = "cache_only"
os.environ["AZURE_AD__CLIENT_ID"] = ""  # tests use the demo header auth, never real SSO
os.environ["LLM_API_KEYS"] = "test-key-1,test-key-2"
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

_db = Path(__file__).resolve().parent.parent / "data" / "test.db"
for suffix in ("", "-wal", "-shm"):
    Path(str(_db) + suffix).unlink(missing_ok=True)
