"""Map SrLC label changes to MedDRA PTs and build the backtest's positive pairs.

Runs on the owner's machine (needs the Anthropic key in .env). Every LLM and FAERS response is
cached, so reruns are free and give the same output.

Steps:
  1. For each change in data/processed/srlc_changes.csv, the LLM lists the newly described
     adverse events as MedDRA PTs, each with a verbatim snippet from the added text
     (src/srlc_mapping.py). Snippets are checked against the added text and PTs against FAERS
     (a PT with zero FAERS reports is rejected); failures get one retry with feedback.
  2. Positive pairs = (drug, PT) mappings with status ok, deduplicated to the EARLIEST change
     date: that is the date the label first described the event in our window.
  3. A seeded random sample of 40 accepted mappings goes to mapping_review.csv for the owner to
     check by hand before Day 4. The seed is fixed so the sample can't be re-drawn.

Outputs (data/processed/): srlc_pt_mappings.csv (every mapping with its status),
srlc_no_event_changes.csv (changes the LLM said add no new event, with its reason),
backtest_pairs.csv, mapping_review.csv.

Usage: python -m scripts.map_changes_to_pt [--limit N] [--estimate]
"""
from __future__ import annotations

import argparse
import csv
import random
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

from src.config import PROJECT_ROOT
from src.faers import HARMONIZED_FILTER, FAERSClient, build_search, event_clause
from src.llm import LLMClient, LLMError, LLMUnavailable
from src.srlc_mapping import build_map_prompt, map_change

PROCESSED = PROJECT_ROOT / "data" / "processed"
CHANGES = PROCESSED / "srlc_changes.csv"
REVIEW_SIZE = 40
REVIEW_SEED = 20170101
# Opus 5.6 list prices, USD per million tokens, for the cost estimate only.
PRICE_IN, PRICE_OUT = 4.00, 20.00


def write_csv(path: Path, fields: list[str], rows: list[dict]) -> None:
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--limit", type=int, help="map only the first N changes (for a trial run)")
    ap.add_argument("--estimate", action="store_true",
                    help="print the number of changes and a rough cost estimate, make no LLM calls")
    args = ap.parse_args(argv)

    with open(CHANGES, newline="") as f:
        changes = list(csv.DictReader(f))
    if args.limit:
        changes = changes[: args.limit]

    if args.estimate:
        chars = sum(len(build_map_prompt(c)) for c in changes) + 2600 * len(changes)  # + system prompt
        tok_in = chars / 4
        tok_out = 600 * len(changes)  # JSON plus low-effort thinking; a rough guess
        cost = tok_in / 1e6 * PRICE_IN + tok_out / 1e6 * PRICE_OUT
        print(f"{len(changes)} changes; roughly {tok_in:,.0f} input and {tok_out:,.0f} output tokens; "
              f"rough cost ${cost:.2f} (retries add a little; cached calls are free)")
        return 0

    llm = LLMClient()
    faers = FAERSClient()
    pt_cache: dict[str, int] = {}

    def pt_reports(pt: str) -> int:
        if pt.lower() not in pt_cache:
            pt_cache[pt.lower()] = faers.count(build_search(HARMONIZED_FILTER, event_clause(pt)))
        return pt_cache[pt.lower()]

    mappings: list[dict] = []
    no_event: list[dict] = []
    counts: Counter = Counter()
    t0 = time.time()
    for i, ch in enumerate(changes, 1):
        print(f"[{i}/{len(changes)}] {ch['change_id']} {ch['drug']} {ch['approval_date']} {ch['section']}",
              file=sys.stderr)
        try:
            res = map_change(ch, llm, pt_reports)
        except LLMUnavailable as exc:
            print(f"LLM unavailable: {exc}", file=sys.stderr)
            return 2
        except LLMError as exc:
            counts["changes_llm_error"] += 1
            print(f"  LLM error, change skipped: {exc}", file=sys.stderr)
            continue
        counts["retries"] += res.attempts - 1
        counts["schema_failures"] += res.schema_failures
        if not res.mappings:
            counts["changes_no_event"] += 1
            no_event.append({**ch, "no_event_reason": res.no_event_reason})
            continue
        counts["changes_with_events"] += 1
        for m in res.mappings:
            counts[f"mappings_{m.status}"] += 1
            mappings.append({
                "change_id": ch["change_id"], "drug": ch["drug"], "approval_date": ch["approval_date"],
                "section": ch["section"], "pt": m.pt, "snippet": m.snippet, "confidence": m.confidence,
                "status": m.status, "faers_event_reports": m.faers_event_reports,
                "added_text": ch["added_text"],
            })

    # Positive pairs: earliest change date per (drug, PT).
    groups: dict[tuple, list[dict]] = defaultdict(list)
    for m in mappings:
        if m["status"] == "ok":
            groups[(m["drug"], m["pt"].upper())].append(m)
    conf_rank = {"high": 3, "medium": 2, "low": 1}
    pairs = []
    for (drug, _), ms in groups.items():
        ms.sort(key=lambda m: (m["approval_date"], m["change_id"]))
        first = ms[0]
        same_day = [m for m in ms if m["approval_date"] == first["approval_date"]]
        pairs.append({
            "drug": drug, "pt": first["pt"], "change_date": first["approval_date"],
            "change_ids": ";".join(m["change_id"] for m in same_day),
            "sections": ";".join(sorted({m["section"] for m in same_day})),
            "confidence": max((m["confidence"] for m in same_day), key=conf_rank.get),
            "snippet": first["snippet"], "faers_event_reports": first["faers_event_reports"],
            "later_changes": len(ms) - len(same_day),
        })
    pairs.sort(key=lambda p: (p["drug"], p["change_date"], p["pt"]))
    for i, p in enumerate(pairs, 1):
        p["pair_id"] = f"P{i:04d}"

    ok = [m for m in mappings if m["status"] == "ok"]
    review = random.Random(REVIEW_SEED).sample(ok, min(REVIEW_SIZE, len(ok)))
    for r in review:
        r["correct"] = ""
        r["notes"] = ""

    write_csv(PROCESSED / "srlc_pt_mappings.csv",
              ["change_id", "drug", "approval_date", "section", "pt", "snippet", "confidence",
               "status", "faers_event_reports"], mappings)
    write_csv(PROCESSED / "srlc_no_event_changes.csv",
              ["change_id", "drug", "approval_date", "section", "subsection", "no_event_reason",
               "added_text"], no_event)
    write_csv(PROCESSED / "backtest_pairs.csv",
              ["pair_id", "drug", "pt", "change_date", "change_ids", "sections", "confidence",
               "snippet", "faers_event_reports", "later_changes"], pairs)
    write_csv(PROCESSED / "mapping_review.csv",
              ["change_id", "drug", "section", "pt", "snippet", "confidence", "added_text",
               "correct", "notes"], review)

    s = llm.stats
    print(f"changes {len(changes)}; " + "; ".join(f"{k} {v}" for k, v in sorted(counts.items())))
    print(f"positive pairs {len(pairs)} from {len({p['drug'] for p in pairs})} drugs; "
          f"by confidence {dict(Counter(p['confidence'] for p in pairs))}")
    print(f"LLM calls {s.api_calls} (cache hits {s.cache_hits}); tokens in/out "
          f"{s.input_tokens:,}/{s.output_tokens:,}; approx cost "
          f"${s.input_tokens / 1e6 * PRICE_IN + s.output_tokens / 1e6 * PRICE_OUT:.2f}; "
          f"{time.time() - t0:.0f}s")
    print(f"review sample: {len(review)} rows in {PROCESSED / 'mapping_review.csv'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
