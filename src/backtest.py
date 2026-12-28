"""Point-in-time backtest engine.

Report counts at any cutoff come from openFDA daily series (`count=receivedate`): one query
per search expression returns the number of reports received on each day, so the 2x2 table
"as of" any date is a sum over days strictly before the cutoff. This is the same no-lookahead
rule as FAERSClient.counts_2x2 (all four counts share the cutoff), checked against it in tests.
"""
from __future__ import annotations

import bisect
from dataclasses import dataclass
from datetime import date

from .disproportionality import DisproportionalityResult, compute_all
from .faers import Counts2x2, FAERSClient, encode_search

FAERS_START = date(2004, 1, 1)  # openFDA FAERS coverage is sparse before 2004


def add_months(d: date, months: int) -> date:
    y, m = divmod(d.month - 1 + months, 12)
    y += d.year
    m += 1
    days = [31, 29 if (y % 4 == 0 and (y % 100 or y % 400 == 0)) else 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]
    return date(y, m, min(d.day, days[m - 1]))


class DailySeries:
    """Cumulative report counts by receive date for one search expression."""

    def __init__(self, points: list[tuple[int, int]]):
        pts = sorted(points)
        self.days = [d for d, _ in pts]
        self.cum = []
        total = 0
        for _, c in pts:
            total += c
            self.cum.append(total)

    def before(self, cutoff: date) -> int:
        """Reports received strictly before ``cutoff``."""
        key = cutoff.year * 10000 + cutoff.month * 100 + cutoff.day
        i = bisect.bisect_left(self.days, key)
        return self.cum[i - 1] if i else 0

    @property
    def first_day(self) -> date | None:
        if not self.days:
            return None
        d = self.days[0]
        return date(d // 10000, d // 100 % 100, d % 100)


class SeriesFAERS:
    def __init__(self, faers: FAERSClient | None = None):
        self.faers = faers or FAERSClient()
        self._mem: dict[str, DailySeries] = {}

    def series(self, search: str) -> DailySeries:
        if search not in self._mem:
            key = f"event:series:receivedate:{search}"
            cached = self.faers.cache.get(key)
            if cached is None:
                body = self.faers._get(f"search={encode_search(search)}&count=receivedate", search)
                cached = [[int(r["time"]), int(r["count"])] for r in body.get("results", [])] if body else []
                self.faers.cache.set(key, cached)
            else:
                self.faers.n_cache_hits += 1
            self._mem[search] = DailySeries([tuple(p) for p in cached])
        return self._mem[search]

    def counts(self, drug: str, event: str, cutoff: date) -> Counts2x2:
        q = self.faers.queries_2x2(drug, event, None)  # no date filter: the cutoff is applied to the series
        got = {k: self.series(s).before(cutoff) for k, s in q.items()}
        return Counts2x2(drug=drug.strip().upper(), event=event.strip(), as_of=cutoff.isoformat(), **got)


def stats_at(sf: SeriesFAERS, drug: str, event: str, cutoff: date) -> tuple[Counts2x2, DisproportionalityResult | None]:
    c = sf.counts(drug, event, cutoff)
    return c, (compute_all(*c.cells()) if c.n > 0 and c.drug_total > 0 else None)


@dataclass
class PairResult:
    flagged_at: dict[str, dict[str, bool]]  # cutoff label -> method -> flagged
    first_crossing: dict[str, date | None]  # method -> earliest quarterly cutoff with a signal
    lead_months: dict[str, float | None]  # method -> months from first crossing to change date
    a_at: dict[str, int]  # cutoff label -> drug-event report count


def quarterly_grid(change: date, start: date = FAERS_START) -> list[date]:
    """change, change-3m, change-6m, ... back to ``start`` (inclusive), oldest first."""
    out, k = [], 0
    while True:
        d = add_months(change, -3 * k)
        if d < start:
            break
        out.append(d)
        k += 1
    return out[::-1]


def months_between(a: date, b: date) -> float:
    return (b - a).days / 30.4375
