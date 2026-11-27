import httpx
import pytest
from fastapi.testclient import TestClient
from openai import AuthenticationError, RateLimitError
from pydantic import BaseModel

from app.llm.client import LLMCacheMiss, LLMClient, LLMError, _extract_json, get_llm
from app.main import app


def test_health():
    with TestClient(app) as c:
        r = c.get("/api/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"


@pytest.mark.parametrize(
    "raw",
    [
        '{"ok": true}',
        '```json\n{"ok": true}\n```',
        '<think>reasoning here</think>{"ok": true}',
        'Sure! Here it is: {"ok": true} Hope that helps.',
    ],
)
def test_extract_json_variants(raw):
    assert _extract_json(raw) == {"ok": True}


def test_extract_json_rejects_garbage():
    with pytest.raises(LLMError):
        _extract_json("no json here")


class _Dummy(BaseModel):
    ok: bool


def test_cache_only_mode_never_calls_llm():
    with pytest.raises(LLMCacheMiss):
        get_llm().structured(stage="test", prompt_version="v0", system="s", user="u", schema=_Dummy)


# ── key / model fallback ─────────────────────────────────────

def _err(cls, status):
    resp = httpx.Response(status, request=httpx.Request("POST", "http://x"))
    return cls("boom", response=resp, body=None)


class _Resp:
    def __init__(self, text):
        msg = type("M", (), {"content": text})()
        self.choices = [type("C", (), {"message": msg, "finish_reason": "stop"})()]
        self.usage = None


class _FakeClient:
    """Raises/returns the scripted outcomes in order, recording how often it was called."""

    def __init__(self, *outcomes):
        self.outcomes, self.calls = list(outcomes), 0
        self.chat = type("Chat", (), {"completions": self})()

    def create(self, **kwargs):
        self.calls += 1
        out = self.outcomes.pop(0)
        if isinstance(out, Exception):
            raise out
        return _Resp(out)


def _llm(clients, models=("m1",)):
    llm = LLMClient()
    llm._clients, llm._models = clients, list(models)
    return llm


def test_rotates_to_backup_key_on_rate_limit():
    a, b = _FakeClient(_err(RateLimitError, 429)), _FakeClient('{"ok": true}')
    text, _, model = _llm([a, b])._chat([{"role": "user", "content": "x"}])
    assert text == '{"ok": true}' and model == "m1" and (a.calls, b.calls) == (1, 1)


def test_rotates_on_invalid_key_then_on_to_next_model():
    k1 = _FakeClient(_err(AuthenticationError, 401), _err(RateLimitError, 429))
    k2 = _FakeClient(_err(RateLimitError, 429), '{"ok": true}')
    _, _, model = _llm([k1, k2], models=("m1", "m2"))._chat([{"role": "user", "content": "x"}])
    assert model == "m2"


def test_all_attempts_fail_raises_llm_error():
    a, b = _FakeClient(_err(RateLimitError, 429)), _FakeClient(_err(RateLimitError, 429))
    with pytest.raises(LLMError, match="All 2 LLM attempts failed"):
        _llm([a, b])._chat([{"role": "user", "content": "x"}])


def test_config_parses_keys_and_models(monkeypatch):
    from app.config import Settings

    s = Settings(llm_api_keys=" k1 , k2,,k3 ", llm_model="a", llm_fallback_models="b, a ,c")
    assert s.api_key_list == ["k1", "k2", "k3"]
    assert s.model_list == ["a", "b", "c"]


def test_sso_session_cookie_is_signed_and_header_ignored(monkeypatch):
    from app.config import get_settings
    from app.services import sso

    tok = sso.sign({"u": "x@example.com", "exp": 9999999999})
    assert sso.unsign(tok)["u"] == "x@example.com"
    assert sso.unsign(tok[:-2] + "aa") is None  # tampered
    assert sso.unsign(sso.sign({"u": "x", "exp": 1})) is None  # expired
    s = get_settings()
    monkeypatch.setattr(type(s), "sso_enabled", property(lambda _: True))
    with TestClient(app) as c:
        assert c.get("/api/me", headers={"X-User-Email": "admin@example.com"}).status_code == 401  # header no longer trusted
        assert c.get("/api/users").json() == []
        assert c.get("/api/auth/config").json() == {"sso": True}
