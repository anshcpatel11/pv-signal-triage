import hashlib

import numpy as np
import pytest

from src.labels import select_label, chunk_label
from src.retrieval import HybridRetriever, LabelIndex, expand_query, rrf, tokenize


def test_rrf_math():
    s = rrf([["a", "b"], ["b", "c"]], k=60)
    assert s["b"] == pytest.approx(1 / 62 + 1 / 61)
    assert s["a"] == pytest.approx(1 / 61) and s["c"] == pytest.approx(1 / 62)
    assert max(s, key=s.get) == "b"


def test_tokenize_drops_stopwords_and_punct():
    assert tokenize("The risk of Lactic-Acidosis (fatal) in patients") == ["risk", "lactic", "acidosis", "fatal"]


class HashEmbedding:
    """Deterministic bag-of-words embedding so the test needs no model download."""

    def __init__(self):
        pass

    def __call__(self, input):
        out = []
        for text in input:
            v = np.zeros(64, dtype=np.float32)
            for t in tokenize(text):
                v[int(hashlib.md5(t.encode()).hexdigest(), 16) % 64] += 1
            out.append(v if v.any() else v + 1e-3)
        return out

    def name(self):
        return "hash-test"

    def is_legacy(self):
        return False

    def supported_spaces(self):
        return ["cosine", "l2", "ip"]


@pytest.fixture
def label():
    return select_label("X", [{
        "set_id": "s1", "version": "1", "effective_time": "20240101",
        "openfda": {"application_number": ["NDA1"]},
        "warnings_and_cautions": ["5.1 Myopathy and Rhabdomyolysis Rare cases of rhabdomyolysis with acute "
                                  "renal failure secondary to myoglobinuria have been reported. "
                                  "5.2 Hepatic Dysfunction Increases in serum transaminases have occurred."],
        "adverse_reactions": ["The most common adverse reactions were nasopharyngitis, arthralgia, diarrhea."],
    }])


class FakeExpansionLLM:
    def __init__(self, phrases):
        self.phrases = phrases

    def json_call(self, **kw):
        import json
        return json.dumps({"phrasings": self.phrases})


def test_hybrid_retrieves_relevant_chunk_first(tmp_path, label):
    idx = LabelIndex(tmp_path / "chroma", embedding_function=HashEmbedding())
    ch = chunk_label(label, max_words=15)
    r = HybridRetriever(idx, llm=None).retrieve(label, ch, "Rhabdomyolysis", k=3)
    assert "rhabdomyolysis" in r.hits[0].chunk.text.lower()
    assert r.hits[0].bm25_best_rank == 1
    assert not r.expansion_used and r.queries == ["Rhabdomyolysis"]


def test_expansion_adds_queries_and_dedupes(tmp_path, label):
    llm = FakeExpansionLLM(["muscle breakdown", "Rhabdomyolysis", "myoglobinuria", "  "])
    exp, notes = expand_query("Rhabdomyolysis", llm)
    assert exp == ["muscle breakdown", "myoglobinuria"] and notes == []
    idx = LabelIndex(tmp_path / "chroma", embedding_function=HashEmbedding())
    r = HybridRetriever(idx, llm=llm).retrieve(label, chunk_label(label, max_words=15), "Rhabdomyolysis", k=2)
    assert r.expansion_used and r.queries[0] == "Rhabdomyolysis" and len(r.queries) == 3


def test_expansion_degrades_without_llm():
    assert expand_query("Headache", None)[0] == []


def test_indexing_is_idempotent(tmp_path, label):
    idx = LabelIndex(tmp_path / "chroma", embedding_function=HashEmbedding())
    ch = chunk_label(label, max_words=15)
    idx.ensure_indexed(label, ch)
    idx.ensure_indexed(label, ch)  # second call must not raise on duplicate ids
    assert len(idx.dense_rank(label, "rhabdomyolysis", 50)) == len(ch)
