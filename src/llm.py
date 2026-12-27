"""Thin, cached wrapper around the Anthropic Messages API for JSON-producing calls.

* Every successful response is cached in SQLite keyed by a hash of the full request
  (model, system prompt, user prompt, schema, effort), so reruns are free and reproducible.
* Structured outputs (``output_config.format``) constrain replies to a JSON schema; callers
  still parse defensively.
* The API key is read by the SDK from the environment (``ANTHROPIC_API_KEY``, loaded from
  .env by src.config). It is never logged or stored.
* Model is configurable with ``PV_LLM_MODEL`` (default claude-opus-5-6).
"""
from __future__ import annotations

import hashlib
import json
import logging
import os
from dataclasses import dataclass, field
from typing import Any

from .cache import SQLiteCache
from .config import CACHE_DIR

log = logging.getLogger(__name__)

DEFAULT_MODEL = "claude-opus-5-6"
FALLBACK_BETA = "server-side-fallback-2026-07-01"


class LLMError(RuntimeError):
    pass


class LLMUnavailable(LLMError):
    """No usable credentials / SDK - callers may degrade gracefully."""


@dataclass
class LLMStats:
    api_calls: int = 0
    cache_hits: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    by_purpose: dict[str, int] = field(default_factory=dict)


class LLMClient:
    def __init__(self, model: str | None = None, cache: SQLiteCache | None = None, client: Any = None,
                 use_fallbacks: bool | None = None):
        self.model = model or os.getenv("PV_LLM_MODEL", DEFAULT_MODEL)
        self.cache = cache if cache is not None else SQLiteCache(CACHE_DIR / "llm.sqlite")
        self._client = client
        if use_fallbacks is None:
            use_fallbacks = os.getenv("PV_LLM_FALLBACKS", "1") != "0"
        self.use_fallbacks = use_fallbacks
        self.stats = LLMStats()

    @property
    def client(self):
        if self._client is None:
            try:
                import anthropic
            except ImportError as exc:  # pragma: no cover
                raise LLMUnavailable("the 'anthropic' package is not installed") from exc
            if not (os.getenv("ANTHROPIC_API_KEY") or os.getenv("ANTHROPIC_AUTH_TOKEN")
                    or os.getenv("ANTHROPIC_PROFILE") or _has_ant_profile()):
                raise LLMUnavailable("no Anthropic credentials found (set ANTHROPIC_API_KEY in .env)")
            self._client = anthropic.Anthropic()
        return self._client

    def cache_key(self, payload: dict) -> str:
        blob = json.dumps({"model": self.model, **payload}, sort_keys=True)
        return "llm:" + hashlib.sha256(blob.encode()).hexdigest()

    def json_call(self, *, system: str, user: str, schema: dict, purpose: str,
                  effort: str = "medium", max_tokens: int = 16000) -> str | None:
        """Return the model's JSON text, or None if the output did not satisfy the schema.

        Raises LLMUnavailable (no credentials) or LLMError (refusal, truncation, API error).
        """
        payload = {"system": system, "user": user, "schema": schema, "effort": effort, "max_tokens": max_tokens}
        key = self.cache_key(payload)
        cached = self.cache.get(key)
        if cached is not None:
            self.stats.cache_hits += 1
            return cached["text"]

        kwargs: dict[str, Any] = dict(
            model=self.model,
            max_tokens=max_tokens,
            system=system,
            messages=[{"role": "user", "content": user}],
            output_config={"effort": effort, "format": {"type": "json_schema", "schema": schema}},
        )
        try:
            if self.use_fallbacks:
                resp = self.client.beta.messages.create(betas=[FALLBACK_BETA], fallbacks="default", **kwargs)
            else:
                resp = self.client.messages.create(**kwargs)
        except LLMUnavailable:
            raise
        except Exception as exc:  # anthropic.APIError subclasses; message never contains the key
            name = type(exc).__name__
            if name in ("AuthenticationError", "PermissionDeniedError"):
                raise LLMUnavailable(f"Anthropic API rejected the credentials ({name})") from None
            raise LLMError(f"Anthropic API call failed ({name}): {getattr(exc, 'message', exc)}") from None

        self.stats.api_calls += 1
        self.stats.by_purpose[purpose] = self.stats.by_purpose.get(purpose, 0) + 1
        usage = getattr(resp, "usage", None)
        if usage is not None:
            self.stats.input_tokens += getattr(usage, "input_tokens", 0) or 0
            self.stats.output_tokens += getattr(usage, "output_tokens", 0) or 0

        stop = getattr(resp, "stop_reason", None)
        if stop == "schema_enforcement_failed":
            log.warning("LLM output failed schema enforcement (purpose=%s)", purpose)
            return None
        if stop == "refusal":
            raise LLMError(f"model declined the request (purpose={purpose})")
        if stop != "end_turn":
            raise LLMError(f"unexpected stop_reason {stop!r} (purpose={purpose})")
        text = next((b.text for b in reversed(resp.content) if getattr(b, "type", None) == "text"), None)
        if text is None:
            raise LLMError(f"no text block in response (purpose={purpose})")
        self.cache.set(key, {"text": text, "model": getattr(resp, "model", self.model), "purpose": purpose})
        return text


def _has_ant_profile() -> bool:
    return os.path.isdir(os.path.expanduser("~/.config/anthropic"))
