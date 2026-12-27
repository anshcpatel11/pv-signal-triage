"""openFDA drug/event (FAERS) client that returns the counts for a 2x2 disproportionality table.

Design decisions (see also docs/OPENFDA_NOTES.md, findings log):

* **Drug matching** uses the harmonized field ``patient.drug.openfda.generic_name.exact``.
  Harmonized names are UPPERCASE and the match is case-sensitive, so names are upper-cased here.
* **Event matching** uses ``patient.reaction.reactionmeddrapt.exact`` (MedDRA Preferred Term).
  Verified case-insensitive. FAERS stores apostrophes as ``^`` ("FOURNIER^S GANGRENE") and openFDA
  rejects ``^`` in queries, so apostrophe terms use an analyzed phrase match (see event_clause).
* **Background population (N):** only reports in which at least one drug carries openFDA name
  harmonization (``_exists_:patient.drug.openfda.generic_name``). Drug matching only ever sees
  harmonized reports, so restricting ``event_total`` and ``N`` to the same population keeps all
  four cells of the 2x2 table drawn from one consistent universe. ``a`` and ``drug_total`` are
  harmonized by construction; the restriction is added to every query anyway so all four
  queries share an identical filter.
* **As-of cutoff:** ``as_of`` means "reports FDA had received *before* this date". It becomes
  ``receivedate:[19000101 TO as_of - 1 day]`` (openFDA ranges are inclusive), applied
  identically to all four counts.
* Counts are report counts (``meta.results.total`` with ``limit=1``). HTTP 404 ``NOT_FOUND``
  means zero matching reports.
"""
from __future__ import annotations

import logging
import random
import time
from dataclasses import dataclass, asdict
from datetime import date, timedelta
from urllib.parse import quote

import requests

from .cache import SQLiteCache
from .config import CACHE_DIR, openfda_api_key

log = logging.getLogger(__name__)

BASE_URL = "https://api.fda.gov/drug/event.json"
DRUG_FIELD = "patient.drug.openfda.generic_name.exact"
EVENT_FIELD = "patient.reaction.reactionmeddrapt.exact"
HARMONIZED_FILTER = "_exists_:patient.drug.openfda.generic_name"
EARLIEST_DATE = "19000101"


class OpenFDAError(RuntimeError):
    pass


@dataclass(frozen=True)
class Counts2x2:
    """Raw openFDA counts. Derive the 2x2 cells with :meth:`cells`."""

    drug: str
    event: str
    as_of: str | None  # ISO date, exclusive upper bound on receivedate; None = all data
    a: int  # reports with drug AND event
    drug_total: int  # reports with drug
    event_total: int  # reports with event
    n: int  # all reports in the background population

    def cells(self) -> tuple[int, int, int, int]:
        a = self.a
        b = self.drug_total - a
        c = self.event_total - a
        d = self.n - self.drug_total - self.event_total + a
        return a, b, c, d

    def to_dict(self) -> dict:
        a, b, c, d = self.cells()
        return {**asdict(self), "b": b, "c": c, "d": d}


def _phrase(field: str, value: str) -> str:
    if '"' in value:
        raise ValueError(f"double quotes are not allowed in openFDA phrase values: {value!r}")
    return f'{field}:"{value}"'


EVENT_FIELD_ANALYZED = "patient.reaction.reactionmeddrapt"
_APOSTROPHES = ("'", "\u2019", "^")


def event_clause(event: str) -> str:
    """Search clause for a MedDRA PT.

    FAERS stores apostrophes as '^' ("FOURNIER^S GANGRENE") and openFDA rejects any query
    containing '^' (HTTP 400), so an exact match is impossible for these terms. For them we
    fall back to a phrase match on the analyzed field with the apostrophe replaced by a space
    ("fournier s gangrene"), which matched exactly the same 2,491 reports as the exact term when
    verified. Caveat: an analyzed phrase can also match a longer PT that contains the phrase.
    """
    e = event.strip()
    if any(a in e for a in _APOSTROPHES):
        for a in _APOSTROPHES:
            e = e.replace(a, " ")
        return _phrase(EVENT_FIELD_ANALYZED, " ".join(e.split()).lower())
    return _phrase(EVENT_FIELD, e)


def _date_range(as_of: date | None) -> str | None:
    if as_of is None:
        return None
    end = as_of - timedelta(days=1)
    return f"receivedate:[{EARLIEST_DATE} TO {end:%Y%m%d}]"


def build_search(*clauses: str | None) -> str:
    """Join non-empty clauses with AND. Returns the *unencoded* search expression."""
    return " AND ".join(c for c in clauses if c)


def encode_search(search: str) -> str:
    """URL-encode a search expression the way openFDA expects (spaces as '+')."""
    # Keep openFDA syntax characters literal; percent-encode everything else.
    return quote(search, safe=':[]_.*').replace("%20", "+")


def parse_as_of(value: str | date | None) -> date | None:
    if value is None or isinstance(value, date):
        return value
    return date.fromisoformat(value)


class FAERSClient:
    def __init__(
        self,
        api_key: str | None = None,
        cache: SQLiteCache | None = None,
        session: requests.Session | None = None,
        max_retries: int = 6,
        min_interval: float = 0.26,  # ~230 req/min, under the 240/min keyed limit
        timeout: float = 60.0,
    ):
        self.api_key = api_key if api_key is not None else openfda_api_key()
        self.cache = cache if cache is not None else SQLiteCache(CACHE_DIR / "openfda.sqlite")
        self.session = session or requests.Session()
        self.max_retries = max_retries
        self.min_interval = min_interval
        self.timeout = timeout
        self._last_request = 0.0
        self.n_api_calls = 0
        self.n_cache_hits = 0

    # ---- low level -------------------------------------------------------------------------
    def count(self, search: str) -> int:
        """Number of reports matching ``search`` (unencoded expression). Cached."""
        cache_key = f"event:count:{search}"
        cached = self.cache.get(cache_key)
        if cached is not None:
            self.n_cache_hits += 1
            return int(cached)
        total = self._fetch_total(search)
        self.cache.set(cache_key, total)
        return total

    def top_terms(self, search: str, field: str = EVENT_FIELD, limit: int = 100) -> list[tuple[str, int]]:
        """Most frequent values of ``field`` among reports matching ``search``. Cached.

        openFDA's count endpoint returns at most 1000 terms; limits above 100 need an API key.
        """
        cache_key = f"event:top:{field}:{limit}:{search}"
        cached = self.cache.get(cache_key)
        if cached is not None:
            self.n_cache_hits += 1
            return [(t, int(c)) for t, c in cached]
        body = self._get(f"search={encode_search(search)}&count={field}&limit={limit}", search)
        terms = [(r["term"], int(r["count"])) for r in body.get("results", [])] if body else []
        self.cache.set(cache_key, terms)
        return terms

    def _fetch_total(self, search: str) -> int:
        body = self._get(f"search={encode_search(search)}&limit=1", search)
        return int(body["meta"]["results"]["total"]) if body else 0

    def _get(self, query: str, search: str) -> dict | None:
        """GET with retries. Returns the JSON body, or None for openFDA's 404 NOT_FOUND (no matches)."""
        if self.api_key:
            query += f"&api_key={self.api_key}"
        for attempt in range(self.max_retries + 1):
            self._throttle()
            try:
                resp = self.session.get(BASE_URL, params=query, timeout=self.timeout)
            except requests.RequestException as exc:
                # Never include the URL (it contains the key) in logs or errors.
                err = f"{type(exc).__name__}"
                if attempt == self.max_retries:
                    raise OpenFDAError(f"network error for search {search!r}: {err}") from None
                self._backoff(attempt, f"network error ({err})", search)
                continue
            self.n_api_calls += 1
            if resp.status_code == 200:
                return resp.json()
            if resp.status_code == 404:
                body = _safe_json(resp)
                if body.get("error", {}).get("code") == "NOT_FOUND":
                    return None
                raise OpenFDAError(f"HTTP 404 for search {search!r}: {body.get('error')}")
            if resp.status_code == 429 or resp.status_code >= 500:
                if attempt == self.max_retries:
                    break
                self._backoff(attempt, f"HTTP {resp.status_code}", search)
                continue
            body = _safe_json(resp)
            raise OpenFDAError(f"HTTP {resp.status_code} for search {search!r}: {body.get('error')}")
        raise OpenFDAError(f"gave up after {self.max_retries} retries for search {search!r}")

    def _throttle(self) -> None:
        wait = self.min_interval - (time.monotonic() - self._last_request)
        if wait > 0:
            time.sleep(wait)
        self._last_request = time.monotonic()

    def _backoff(self, attempt: int, reason: str, search: str) -> None:
        delay = min(60.0, 2.0**attempt) + random.uniform(0, 1)
        log.warning("openFDA %s; retry %d in %.1fs (search=%r)", reason, attempt + 1, delay, search)
        time.sleep(delay)

    # ---- 2x2 -------------------------------------------------------------------------------
    def queries_2x2(self, drug: str, event: str, as_of: str | date | None = None) -> dict[str, str]:
        """The four search expressions, sharing the same harmonization and date filters."""
        drug_clause = _phrase(DRUG_FIELD, drug.strip().upper())
        ev_clause = event_clause(event)
        common = [HARMONIZED_FILTER, _date_range(parse_as_of(as_of))]
        return {
            "a": build_search(drug_clause, ev_clause, *common),
            "drug_total": build_search(drug_clause, *common),
            "event_total": build_search(ev_clause, *common),
            "n": build_search(*common),
        }

    def counts_2x2(self, drug: str, event: str, as_of: str | date | None = None) -> Counts2x2:
        as_of_d = parse_as_of(as_of)
        q = self.queries_2x2(drug, event, as_of_d)
        got = {k: self.count(s) for k, s in q.items()}
        return Counts2x2(
            drug=drug.strip().upper(),
            event=event.strip(),
            as_of=as_of_d.isoformat() if as_of_d else None,
            **got,
        )


def _safe_json(resp: requests.Response) -> dict:
    try:
        return resp.json()
    except ValueError:
        return {}
