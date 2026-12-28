"""FDA drug labels from openFDA drug/label: fetch, select one label per drug, section-aware chunks.

Label selection rule (applied to every drug, documented in docs/OPENFDA_NOTES.md):
  1. Search ``openfda.generic_name.exact`` (UPPERCASE, case-sensitive, like the FAERS field).
  2. Prefer labels whose ``openfda.application_number`` is an NDA or BLA (the innovator /
     reference product, including repackagers of it) over ANDA generics.
  3. Within that group take the most recent ``effective_time``; ties broken by higher
     ``version``, then ``set_id`` (deterministic).
  4. If no NDA/BLA label exists, apply step 3 to all labels for the generic name.
Single-ingredient matching is implied: combination products have a different generic name
(e.g. "CANAGLIFLOZIN AND METFORMIN HYDROCHLORIDE") and do not match the exact query.

Chunk text is whitespace-normalized label text, so every chunk is a verbatim (modulo
whitespace) slice of the label. That is what the citation verifier checks quotes against.
"""
from __future__ import annotations

import logging
import re
import time
from dataclasses import dataclass, field

import requests

from .cache import SQLiteCache
from .config import CACHE_DIR, openfda_api_key
from .faers import encode_search

log = logging.getLogger(__name__)

LABEL_URL = "https://api.fda.gov/drug/label.json"

# Safety-relevant sections, in display order. warnings_and_cautions is the PLR (newer) format;
# warnings / precautions are the older non-PLR format.
SECTIONS = (
    "boxed_warning",
    "warnings_and_cautions",
    "warnings",
    "precautions",
    "adverse_reactions",
    "contraindications",
)
SECTION_TITLES = {
    "boxed_warning": "Boxed Warning",
    "warnings_and_cautions": "Warnings and Precautions",
    "warnings": "Warnings",
    "precautions": "Precautions",
    "adverse_reactions": "Adverse Reactions",
    "contraindications": "Contraindications",
}

_WS = re.compile(r"\s+")
# Sentence boundary: end punctuation followed by whitespace and an uppercase letter, digit or "(".
_SENT = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9(\[])")


def normalize_ws(text: str) -> str:
    return _WS.sub(" ", text).strip()


@dataclass(frozen=True)
class Label:
    drug: str
    set_id: str
    version: str
    effective_time: str  # YYYYMMDD
    application_number: str
    brand_name: str
    manufacturer: str
    sections: dict[str, str] = field(default_factory=dict)  # section -> normalized text

    @property
    def key(self) -> str:
        return f"{self.set_id}:{self.version}"

    @property
    def effective_date(self) -> str:
        t = self.effective_time
        return f"{t[:4]}-{t[4:6]}-{t[6:8]}" if len(t) == 8 else t


@dataclass(frozen=True)
class Chunk:
    chunk_id: str
    section: str
    text: str
    set_id: str
    version: str
    effective_time: str
    position: int  # order within the label

    @property
    def section_title(self) -> str:
        return SECTION_TITLES.get(self.section, self.section)


# ---- fetching ------------------------------------------------------------------------------
class LabelClient:
    def __init__(self, cache: SQLiteCache | None = None, session: requests.Session | None = None,
                 api_key: str | None = None, timeout: float = 60.0):
        self.cache = cache if cache is not None else SQLiteCache(CACHE_DIR / "openfda.sqlite")
        self.session = session or requests.Session()
        self.api_key = api_key if api_key is not None else openfda_api_key()
        self.timeout = timeout

    def _search(self, search: str, limit: int = 20) -> list[dict]:
        cache_key = f"label:search:{search}:limit={limit}"
        cached = self.cache.get(cache_key)
        if cached is not None:
            return cached
        query = f"search={encode_search(search)}&limit={limit}&sort=effective_time:desc"
        if self.api_key:
            query += f"&api_key={self.api_key}"
        resp = None
        for attempt in range(5):
            resp = self.session.get(LABEL_URL, params=query, timeout=self.timeout)
            if resp.status_code in (429, 500, 502, 503):
                time.sleep(2 ** attempt)
                continue
            break
        if resp.status_code == 404:
            records: list[dict] = []
        elif resp.status_code == 200:
            records = [_trim(r) for r in resp.json().get("results", [])]
        else:
            raise RuntimeError(f"openFDA label search failed with HTTP {resp.status_code} for {search!r}")
        self.cache.set(cache_key, records)
        return records

    def candidates(self, drug: str) -> list[dict]:
        name = drug.strip().upper()
        base = f'openfda.generic_name.exact:"{name}"'
        innovator = self._search(f"{base} AND (openfda.application_number:NDA* OR openfda.application_number:BLA*)")
        return innovator if innovator else self._search(base)

    def get_label(self, drug: str) -> Label | None:
        return select_label(drug, self.candidates(drug))

    def get_label_by_set_id(self, drug: str, set_id: str) -> Label | None:
        """The latest openFDA version of one specific label (used when a label was fixed in advance,
        e.g. the one a human labeled, so a newer cached search can't swap in another product)."""
        return select_label(drug, self._search(f'set_id:"{set_id}"', limit=5))


def _trim(record: dict) -> dict:
    """Keep only the fields we use (label records are large)."""
    o = record.get("openfda", {})
    out = {k: record[k] for k in SECTIONS if k in record}
    out.update(
        set_id=record.get("set_id", ""),
        version=str(record.get("version", "")),
        effective_time=record.get("effective_time", ""),
        openfda={
            "application_number": o.get("application_number", []),
            "brand_name": o.get("brand_name", []),
            "manufacturer_name": o.get("manufacturer_name", []),
            "generic_name": o.get("generic_name", []),
        },
    )
    return out


def _is_innovator(rec: dict) -> bool:
    return any(a.startswith(("NDA", "BLA")) for a in rec.get("openfda", {}).get("application_number", []))


def _version_num(v: str) -> int:
    try:
        return int(v)
    except (TypeError, ValueError):
        return -1


def select_label(drug: str, records: list[dict]) -> Label | None:
    """Apply the documented single-label selection rule to raw openFDA label records."""
    if not records:
        return None
    pool = [r for r in records if _is_innovator(r)] or list(records)
    pool.sort(key=lambda r: r.get("set_id", ""))  # final tie-break: set_id ascending
    pool.sort(key=lambda r: (r.get("effective_time", ""), _version_num(r.get("version", ""))), reverse=True)
    best = pool[0]
    o = best.get("openfda", {})
    sections = {}
    for s in SECTIONS:
        blocks = best.get(s)
        if blocks:
            text = normalize_ws(" ".join(blocks))
            if text:
                sections[s] = text
    return Label(
        drug=drug.strip().upper(),
        set_id=best.get("set_id", ""),
        version=str(best.get("version", "")),
        effective_time=best.get("effective_time", ""),
        application_number=", ".join(o.get("application_number", [])),
        brand_name=", ".join(o.get("brand_name", [])),
        manufacturer=", ".join(o.get("manufacturer_name", [])),
        sections=sections,
    )


# ---- chunking ------------------------------------------------------------------------------
def split_sentences(text: str) -> list[str]:
    return [s for s in _SENT.split(text) if s]


def chunk_section(text: str, max_words: int = 120, overlap_sentences: int = 1) -> list[str]:
    """Greedy sentence packing into ~max_words chunks with a one-sentence overlap.

    Sentences longer than max_words (flattened tables) are split on word boundaries.
    Each chunk is a contiguous slice of ``text`` joined by single spaces, so it is a
    substring of the whitespace-normalized section text.
    """
    pieces: list[str] = []
    for sent in split_sentences(text):
        words = sent.split(" ")
        if len(words) <= max_words:
            pieces.append(sent)
        else:
            pieces.extend(" ".join(words[i:i + max_words]) for i in range(0, len(words), max_words))

    chunks: list[str] = []
    cur: list[str] = []
    cur_words = 0
    for p in pieces:
        n = len(p.split(" "))
        if cur and cur_words + n > max_words:
            chunks.append(" ".join(cur))
            cur = cur[-overlap_sentences:] if overlap_sentences else []
            cur_words = sum(len(x.split(" ")) for x in cur)
            if cur and cur_words + n > max_words:  # overlap sentence too big to carry
                cur, cur_words = [], 0
        cur.append(p)
        cur_words += n
    if cur:
        chunks.append(" ".join(cur))
    return chunks


def chunk_label(label: Label, max_words: int = 120) -> list[Chunk]:
    out: list[Chunk] = []
    pos = 0
    for section in SECTIONS:
        text = label.sections.get(section)
        if not text:
            continue
        for i, piece in enumerate(chunk_section(text, max_words=max_words)):
            out.append(Chunk(
                chunk_id=f"{label.set_id}:{label.version}:{section}:{i}",
                section=section,
                text=piece,
                set_id=label.set_id,
                version=label.version,
                effective_time=label.effective_time,
                position=pos,
            ))
            pos += 1
    return out
