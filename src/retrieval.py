"""Hybrid retrieval over one drug's label chunks: BM25 + dense embeddings, fused with RRF.

* Dense: Chroma (persistent, local) stores chunk embeddings from its default ONNX
  all-MiniLM-L6-v2 model (the same model sentence-transformers ships, run without PyTorch).
  Ranking is exact cosine similarity over one label's chunks.
* Sparse: rank-bm25 (Okapi) over the same chunks.
* Queries: the MedDRA PT plus LLM-generated label phrasings (query expansion), because
  label prose rarely uses the exact PT and a small general embedding model handles medical
  synonyms poorly (e.g. "Rhabdomyolysis" vs "muscle breakdown").
* Fusion: reciprocal rank fusion, score(chunk) = sum over ranked lists of 1 / (k + rank),
  k = 60, across a BM25 list and a dense list for every query.
"""
from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
from rank_bm25 import BM25Okapi

from .config import CACHE_DIR
from .labels import Chunk, Label
from .llm import LLMClient, LLMError, LLMUnavailable

log = logging.getLogger(__name__)

RRF_K = 60
_TOKEN = re.compile(r"[a-z0-9]+")
_STOP = frozenset(
    "a an and are as at be by for from has have in is it its of on or that the to was were with "
    "this these those which may can been not no patients patient".split()
)


def tokenize(text: str) -> list[str]:
    return [t for t in _TOKEN.findall(text.lower()) if t not in _STOP]


def rrf(ranked_lists: list[list[str]], k: int = RRF_K) -> dict[str, float]:
    """Reciprocal rank fusion. Ranks are 1-based positions in each list."""
    scores: dict[str, float] = {}
    for lst in ranked_lists:
        for rank, item in enumerate(lst, start=1):
            scores[item] = scores.get(item, 0.0) + 1.0 / (k + rank)
    return scores


@dataclass
class Retrieved:
    chunk: Chunk
    score: float
    bm25_best_rank: int | None = None
    dense_best_rank: int | None = None


@dataclass
class RetrievalResult:
    queries: list[str]
    hits: list[Retrieved]
    expansion_used: bool
    notes: list[str] = field(default_factory=list)


# ---- query expansion -----------------------------------------------------------------------
EXPANSION_SYSTEM = (
    "You help search US FDA drug labels (prescribing information) for adverse events. "
    "Given a MedDRA Preferred Term, list the different ways a label might word the same event: "
    "exact clinical synonyms, the phrasing typically used in Warnings and Precautions or Adverse "
    "Reactions sections, common abbreviations, plain-language descriptions, and the key lab or "
    "clinical findings that define it. Keep each phrase short (1-6 words). Do not include broader "
    "or unrelated conditions."
)
EXPANSION_SCHEMA = {
    "type": "object",
    "properties": {"phrasings": {"type": "array", "items": {"type": "string"}}},
    "required": ["phrasings"],
    "additionalProperties": False,
}


def expand_query(event: str, llm: LLMClient | None, max_terms: int = 8) -> tuple[list[str], list[str]]:
    """Return (expansions, notes). Degrades to no expansions if the LLM is unavailable."""
    if llm is None:
        return [], ["query expansion skipped (no LLM configured)"]
    try:
        text = llm.json_call(system=EXPANSION_SYSTEM, user=f"MedDRA Preferred Term: {event}",
                             schema=EXPANSION_SCHEMA, purpose="query_expansion", effort="low", max_tokens=4000)
    except LLMUnavailable as exc:
        return [], [f"query expansion skipped: {exc}"]
    except LLMError as exc:
        log.warning("query expansion failed: %s", exc)
        return [], [f"query expansion failed: {exc}"]
    if text is None:
        return [], ["query expansion returned no valid output"]
    try:
        phrases = json.loads(text).get("phrasings", [])
    except (json.JSONDecodeError, AttributeError):
        return [], ["query expansion returned malformed JSON"]
    seen = {event.lower()}
    out = []
    for p in phrases:
        if isinstance(p, str) and p.strip() and p.strip().lower() not in seen:
            seen.add(p.strip().lower())
            out.append(p.strip())
    return out[:max_terms], []


# ---- index ---------------------------------------------------------------------------------
class LabelIndex:
    """Persistent Chroma collection holding chunks for any number of labels."""

    def __init__(self, persist_dir: Path | str | None = None, embedding_function=None,
                 collection: str = "label_chunks"):
        import chromadb
        from chromadb.utils.embedding_functions import DefaultEmbeddingFunction

        path = Path(persist_dir) if persist_dir else CACHE_DIR / "chroma"
        path.mkdir(parents=True, exist_ok=True)
        self._client = chromadb.PersistentClient(path=str(path))
        self._ef = embedding_function or DefaultEmbeddingFunction()
        self._col = self._client.get_or_create_collection(
            collection, embedding_function=self._ef, metadata={"hnsw:space": "cosine"}
        )
        self._mats: dict[str, tuple[list[str], np.ndarray]] = {}

    def ensure_indexed(self, label: Label, chunks: list[Chunk]) -> None:
        existing = self._col.get(where={"label_key": label.key}, limit=1)
        if existing["ids"]:
            return
        if not chunks:
            return
        self._col.add(
            ids=[c.chunk_id for c in chunks],
            documents=[c.text for c in chunks],
            metadatas=[{"label_key": label.key, "section": c.section, "set_id": c.set_id,
                        "version": c.version, "effective_time": c.effective_time} for c in chunks],
        )

    def dense_rank(self, label: Label, query: str, n: int) -> list[str]:
        """Exact cosine ranking over this label's stored embeddings.

        Chroma's HNSW search with a metadata filter can return fewer than n results when the
        filtered subset is small relative to the collection, so we rank exactly with numpy
        (labels have at most a few hundred chunks). Chroma remains the embedding store/cache.
        """
        ids, mat = self._label_matrix(label)
        if not ids:
            return []
        q = np.asarray(self._ef([query])[0], dtype=np.float32)
        q /= np.linalg.norm(q) or 1.0
        sims = mat @ q
        order = sorted(range(len(ids)), key=lambda i: (-float(sims[i]), i))
        return [ids[i] for i in order[:n]]

    def _label_matrix(self, label: Label) -> tuple[list[str], "np.ndarray"]:
        if label.key not in self._mats:
            got = self._col.get(where={"label_key": label.key}, include=["embeddings"])
            ids = list(got["ids"])
            mat = np.asarray(got["embeddings"], dtype=np.float32) if ids else np.zeros((0, 1), np.float32)
            if ids:
                mat /= np.linalg.norm(mat, axis=1, keepdims=True).clip(min=1e-12)
            self._mats[label.key] = (ids, mat)
        return self._mats[label.key]


class HybridRetriever:
    def __init__(self, index: LabelIndex | None = None, llm: LLMClient | None = None,
                 per_list: int = 20):
        self.index = index or LabelIndex()
        self.llm = llm
        self.per_list = per_list

    def retrieve(self, label: Label, chunks: list[Chunk], event: str, k: int = 8,
                 expand: bool = True) -> RetrievalResult:
        if not chunks:
            return RetrievalResult(queries=[event], hits=[], expansion_used=False, notes=["label has no safety sections"])
        expansions, notes = expand_query(event, self.llm if expand else None)
        queries = [event] + expansions

        self.index.ensure_indexed(label, chunks)
        by_id = {c.chunk_id: c for c in chunks}
        bm25 = BM25Okapi([tokenize(c.text) for c in chunks])
        n = min(self.per_list, len(chunks))

        lists: list[list[str]] = []
        best_bm25: dict[str, int] = {}
        best_dense: dict[str, int] = {}
        for q in queries:
            q_tokens = tokenize(q)
            if q_tokens:
                scores = bm25.get_scores(q_tokens)
                order = sorted(range(len(chunks)), key=lambda i: (-scores[i], i))
                ranked = [chunks[i].chunk_id for i in order[:n] if scores[i] > 0]
                if ranked:
                    lists.append(ranked)
                    for r, cid in enumerate(ranked, 1):
                        best_bm25[cid] = min(best_bm25.get(cid, r), r)
            dense = self.index.dense_rank(label, q, n)
            lists.append(dense)
            for r, cid in enumerate(dense, 1):
                best_dense[cid] = min(best_dense.get(cid, r), r)

        fused = rrf(lists)
        top = sorted(fused.items(), key=lambda kv: (-kv[1], by_id[kv[0]].position))[:k]
        hits = [Retrieved(by_id[cid], score, best_bm25.get(cid), best_dense.get(cid)) for cid, score in top]
        return RetrievalResult(queries=queries, hits=hits, expansion_used=bool(expansions), notes=notes)
