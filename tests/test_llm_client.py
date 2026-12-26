"""Exercise LLMClient through the real Anthropic SDK against a mock HTTP transport.

No network and no real key: this checks request serialization (model, effort, JSON-schema
output format, fallbacks beta) and response handling (stop reasons, caching).
"""
import json

import anthropic
import httpx2 as httpx
import pytest

from src.cache import SQLiteCache
from src.llm import FALLBACK_BETA, LLMClient, LLMError

SCHEMA = {"type": "object", "properties": {"x": {"type": "string"}}, "required": ["x"], "additionalProperties": False}


def make(tmp_path, stop_reason="end_turn", text='{"x": "y"}', status=200, use_fallbacks=True):
    seen = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append({"url": str(request.url), "headers": dict(request.headers), "body": json.loads(request.content)})
        if status != 200:
            return httpx.Response(status, json={"type": "error", "error": {"type": "api_error", "message": "nope"}})
        return httpx.Response(200, json={
            "id": "msg_test", "type": "message", "role": "assistant", "model": "claude-opus-5-6",
            "content": [{"type": "text", "text": text}], "stop_reason": stop_reason, "stop_sequence": None,
            "usage": {"input_tokens": 11, "output_tokens": 7},
        })

    sdk = anthropic.Anthropic(api_key="test-dummy-key", max_retries=0,
                              http_client=httpx.Client(transport=httpx.MockTransport(handler)))
    client = LLMClient(model="claude-opus-5-6", cache=SQLiteCache(tmp_path / "llm.sqlite"), client=sdk,
                       use_fallbacks=use_fallbacks)
    return client, seen


def call(c):
    return c.json_call(system="sys", user="hello", schema=SCHEMA, purpose="test", effort="low", max_tokens=1000)


def test_request_shape_and_caching(tmp_path):
    c, seen = make(tmp_path)
    assert call(c) == '{"x": "y"}'
    body, headers = seen[0]["body"], seen[0]["headers"]
    assert body["model"] == "claude-opus-5-6"
    assert body["output_config"] == {"effort": "low", "format": {"type": "json_schema", "schema": SCHEMA}}
    assert body["fallbacks"] == "default"
    assert FALLBACK_BETA in headers.get("anthropic-beta", "")
    assert body["messages"] == [{"role": "user", "content": "hello"}] and body["system"] == "sys"
    assert "thinking" not in body and "temperature" not in body
    # second identical call is served from cache: no new HTTP request
    assert call(c) == '{"x": "y"}' and len(seen) == 1
    assert c.stats.api_calls == 1 and c.stats.cache_hits == 1 and c.stats.input_tokens == 11


def test_without_fallbacks_uses_plain_endpoint(tmp_path):
    c, seen = make(tmp_path, use_fallbacks=False)
    call(c)
    assert "fallbacks" not in seen[0]["body"]


def test_schema_enforcement_failed_returns_none_and_is_not_cached(tmp_path):
    c, seen = make(tmp_path, stop_reason="schema_enforcement_failed")
    assert call(c) is None
    assert call(c) is None and len(seen) == 2


def test_refusal_raises(tmp_path):
    c, _ = make(tmp_path, stop_reason="refusal")
    with pytest.raises(LLMError):
        call(c)


def test_api_error_wrapped_without_key(tmp_path):
    c, _ = make(tmp_path, status=500)
    with pytest.raises(LLMError) as e:
        call(c)
    assert "test-dummy-key" not in str(e.value)
