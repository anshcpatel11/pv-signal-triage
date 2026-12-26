"""Live end-to-end checks against the real Anthropic API. Run on a machine with a key:

    pytest -m llm
"""
import os

import pytest

from src.llm import LLMClient
from src.triage import KNOWN, Triage

pytestmark = [pytest.mark.llm, pytest.mark.integration,
              pytest.mark.skipif(not os.getenv("ANTHROPIC_API_KEY"), reason="no ANTHROPIC_API_KEY")]


def test_boxed_warning_pair_is_known_with_verified_quote():
    res = Triage(llm=LLMClient()).run("METFORMIN HYDROCHLORIDE", "Lactic acidosis")
    assert res.verdict == KNOWN
    assert res.judge.quotes and not res.judge.unverified
    chunk_texts = " ".join(h.chunk.text for h in res.retrieval.hits)
    assert all(q.text in chunk_texts for q in res.judge.quotes)
