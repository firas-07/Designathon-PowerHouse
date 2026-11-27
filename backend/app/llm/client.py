"""The ONLY module that talks to the LLM.

OpenAI-compatible endpoint (OpenRouter by default). Agents call `structured()`
and get back a validated Pydantic object, never raw text.

Features:
- several API keys + fallback models: on rate limit / auth / quota / 5xx / timeout the
  call moves to the next key, then to the next model (free tiers return 429 often)
- disk cache keyed by (stage, prompt_version, model, input) -> offline-safe demos
- JSON mode with automatic fallback to "extract JSON from text"
- strips <think>...</think> reasoning blocks some DeepSeek builds emit
- one corrective retry when output fails schema validation
- returns usage so the stage can write it into its AuditEvent
"""
from __future__ import annotations

import hashlib
import json
import logging
import re
import threading
import time
from dataclasses import dataclass, field
from datetime import UTC
from typing import Any, TypeVar

from openai import (
    APIConnectionError,
    APIStatusError,
    APITimeoutError,
    AuthenticationError,
    BadRequestError,
    InternalServerError,
    OpenAI,
    PermissionDeniedError,
    RateLimitError,
)
from pydantic import BaseModel, ValidationError

from app.config import get_settings

log = logging.getLogger(__name__)
T = TypeVar("T", bound=BaseModel)


class LLMError(RuntimeError):
    """LLM call failed or returned unusable output. Item must go to manual review."""


class LLMQuotaError(LLMError):
    """Every API key has used up its daily free-model quota."""


class LLMCacheMiss(LLMError):
    """LLM_MODE=cache_only and no cached answer exists."""


@dataclass
class LLMResult:
    data: BaseModel
    model: str
    prompt_version: str
    cached: bool
    usage: dict[str, int] = field(default_factory=dict)
    latency_ms: int = 0


# Errors where trying the next key / model can help. Everything else fails fast.
_ROTATE_ON = (
    AuthenticationError,
    PermissionDeniedError,
    RateLimitError,
    InternalServerError,
    APITimeoutError,
    APIConnectionError,
)
_ROTATE_STATUS = (402, 404)  # out of credits, model unavailable

_QUOTA_MSG = (
    "The AI service's daily request quota is used up on every API key. "
    "Add another API key / enable billing with the AI provider, or retry after the quota resets (00:00 UTC on OpenRouter, midnight Pacific on Google). "
    "Results already produced are saved and nothing was lost."
)


def _next_utc_midnight() -> float:
    from datetime import datetime, timedelta

    n = datetime.now(UTC)
    return (n.replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(days=1)).timestamp()


_THINK_RE = re.compile(r"<think>.*?</think>", re.DOTALL | re.IGNORECASE)
_FENCE_RE = re.compile(r"```(?:json)?\s*(.*?)```", re.DOTALL | re.IGNORECASE)


def _extract_json(text: str) -> Any:
    text = _THINK_RE.sub("", text).strip()
    m = _FENCE_RE.search(text)
    if m:
        text = m.group(1).strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass
    # fall back to the outermost {...} or [...]
    for open_, close in (("{", "}"), ("[", "]")):
        start, end = text.find(open_), text.rfind(close)
        if start != -1 and end > start:
            try:
                return json.loads(text[start : end + 1])
            except json.JSONDecodeError:
                continue
    raise LLMError("Model output was not valid JSON")


def _cache_key(stage: str, prompt_version: str, model: str, system: str, user: str, schema: dict) -> str:
    payload = json.dumps(
        {"stage": stage, "pv": prompt_version, "model": model, "system": system, "user": user, "schema": schema},
        sort_keys=True,
        ensure_ascii=False,
    )
    return hashlib.sha256(payload.encode()).hexdigest()


class LLMClient:
    def __init__(self) -> None:
        s = get_settings()
        self.s = s
        keys = s.api_key_list
        if not keys:
            raise LLMError("No LLM API key configured. Set LLM_API_KEYS in .env")
        self._models = s.model_list
        # max_retries=0: rotating across keys/models replaces the SDK's own retry/backoff
        self._clients = [
            OpenAI(
                base_url=s.llm_base_url,
                api_key=k,
                timeout=s.llm_timeout_seconds,
                max_retries=0,
                default_headers={"X-Title": s.app_name},
            )
            for k in keys
        ]
        self._json_mode = s.llm_json_mode
        self._exhausted_until: dict[int, float] = {}  # key slot -> epoch seconds (daily free quota used up)
        self._lock = threading.Lock()
        s.cache_path.mkdir(parents=True, exist_ok=True)

    # ── public ───────────────────────────────────────────────
    def structured(
        self,
        *,
        stage: str,
        prompt_version: str,
        system: str,
        user: str,
        schema: type[T],
    ) -> LLMResult:
        json_schema = schema.model_json_schema()
        key = _cache_key(stage, prompt_version, self._models[0], system, user, json_schema)
        cache_file = self.s.cache_path / f"{stage}-{key[:24]}.json"

        if self.s.llm_mode in ("cache_first", "cache_only") and cache_file.exists():
            cached = json.loads(cache_file.read_text())
            return LLMResult(
                data=schema.model_validate(cached["data"]),
                model=cached["model"],
                prompt_version=prompt_version,
                cached=True,
                usage=cached.get("usage", {}),
            )
        if self.s.llm_mode == "cache_only":
            raise LLMCacheMiss(f"No cached LLM output for stage={stage} ({cache_file.name})")

        sys_prompt = (
            f"{system}\n\nRespond with ONE JSON object only, no prose, no markdown fences. "
            f"It must validate against this JSON Schema:\n{json.dumps(json_schema, ensure_ascii=False)}"
        )
        messages: list[dict[str, str]] = [
            {"role": "system", "content": sys_prompt},
            {"role": "user", "content": user},
        ]

        t0 = time.perf_counter()
        text, usage, model_used = self._chat(messages)
        try:
            data = schema.model_validate(_extract_json(text))
        except (LLMError, ValidationError) as err:
            log.warning("LLM output invalid for %s, retrying once: %s", stage, err)
            messages += [
                {"role": "assistant", "content": text},
                {"role": "user", "content": f"Your previous answer was invalid: {err}. Return corrected JSON only."},
            ]
            text, usage2, model_used = self._chat(messages)
            usage = {k: usage.get(k, 0) + usage2.get(k, 0) for k in set(usage) | set(usage2)}
            try:
                data = schema.model_validate(_extract_json(text))
            except (LLMError, ValidationError) as err2:
                raise LLMError(f"{stage}: output failed validation twice: {err2}") from err2
        latency = int((time.perf_counter() - t0) * 1000)

        cache_file.write_text(
            json.dumps(
                {"data": data.model_dump(mode="json"), "model": model_used, "usage": usage, "stage": stage, "prompt_version": prompt_version},
                ensure_ascii=False,
                indent=2,
            )
        )
        return LLMResult(data=data, model=model_used, prompt_version=prompt_version, cached=False, usage=usage, latency_ms=latency)

    def ping(self) -> dict[str, Any]:
        """Tiny live call used by /health/llm and scripts/check_env.py."""
        t0 = time.perf_counter()
        text, usage, model_used = self._chat(
            [
                {"role": "system", "content": "Reply with JSON only."},
                {"role": "user", "content": 'Return exactly {"ok": true}'},
            ],
            max_tokens=50,
        )
        return {
            "ok": _extract_json(text).get("ok") is True,
            "model": model_used,
            "keys_configured": len(self._clients),
            "json_mode": self._json_mode,
            "latency_ms": int((time.perf_counter() - t0) * 1000),
            "usage": usage,
        }

    # ── internal ─────────────────────────────────────────────
    def _create(self, client: OpenAI, kwargs: dict[str, Any]):
        if self._json_mode:
            kwargs["response_format"] = {"type": "json_object"}
        try:
            return client.chat.completions.create(**kwargs)
        except BadRequestError as e:
            if self._json_mode and "response_format" in str(e).lower():
                log.warning("Endpoint rejected JSON mode; falling back to plain text JSON.")
                self._json_mode = False
                kwargs.pop("response_format", None)
                return client.chat.completions.create(**kwargs)
            raise

    def _chat(self, messages: list[dict[str, str]], max_tokens: int | None = None) -> tuple[str, dict[str, int], str]:
        """Try every (model, key) pair in order. Returns (text, usage, model_used)."""
        last: Exception | None = None
        tried = 0
        now = time.time()
        live = [i for i in range(len(self._clients)) if self._exhausted_until.get(i, 0) <= now]
        if not live:
            raise LLMQuotaError(_QUOTA_MSG)
        for model in self._models:
            for slot, client in enumerate(self._clients, 1):
                if (slot - 1) not in live or self._exhausted_until.get(slot - 1, 0) > time.time():
                    continue
                tried += 1
                kwargs: dict[str, Any] = {
                    "model": model,
                    "messages": messages,
                    "temperature": self.s.llm_temperature,
                    "max_tokens": max_tokens or self.s.llm_max_tokens,
                }
                try:
                    resp = self._create(client, kwargs)
                except _ROTATE_ON as e:
                    if isinstance(e, RateLimitError) and "per-day" in str(e) and "openrouter" in self.s.llm_base_url:
                        with self._lock:  # daily free quota gone for this key: stop using it until the UTC day rolls over
                            self._exhausted_until[slot - 1] = _next_utc_midnight()
                        log.warning("LLM key #%d: daily free-model quota used up", slot)
                    else:
                        log.warning("LLM %s via key #%d failed (%s); trying next", model, slot, type(e).__name__)
                    last = e
                    continue
                except BadRequestError as e:
                    raise LLMError(f"LLM rejected the request: {e}") from e
                except APIStatusError as e:
                    if e.status_code in _ROTATE_STATUS:
                        log.warning("LLM %s via key #%d failed (HTTP %d); trying next", model, slot, e.status_code)
                        last = e
                        continue
                    raise LLMError(f"LLM error {e.status_code}: {e.message}") from e

                if not resp.choices:  # OpenRouter can return 200 with an error body and no choices
                    log.warning("LLM %s via key #%d returned no choices; trying next", model, slot)
                    last = LLMError("empty response")
                    continue
                choice = resp.choices[0]
                if choice.finish_reason == "length":
                    raise LLMError("LLM output was cut off (max_tokens). Raise LLM_MAX_TOKENS or shrink input.")
                usage = resp.usage.model_dump() if resp.usage else {}
                usage = {k: v for k, v in usage.items() if isinstance(v, int)}
                return choice.message.content or "", usage, model
        if tried and all(self._exhausted_until.get(i, 0) > time.time() for i in range(len(self._clients))):
            raise LLMQuotaError(_QUOTA_MSG)
        raise LLMError(
            f"All {tried} LLM attempts failed ({len(self._models)} model(s) x {len(self._clients)} key(s)). Last error: {last}"
        )


_client: LLMClient | None = None


def get_llm() -> LLMClient:
    global _client
    if _client is None:
        _client = LLMClient()
    return _client
