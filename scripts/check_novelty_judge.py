"""Second novelty pass: run the Day 2 label judge on the PRIOR label version.

Runs on the owner's machine (needs the Anthropic key). All responses are cached.

Why: the lexical check in scripts/check_novelty.py only finds exact wording. Validated against
the owner's 40-row review, it missed 8 of 20 events the owner judged not new, all rewordings
(e.g. "acute interstitial nephritis" vs "tubulointerstitial nephritis").

Rules (fixed before any backtest statistic was computed):
  1. Pairs the lexical check found on the prior label stay "not_new".
  2. Generic-label fallback can only show an event was present. A generic label that LACKS the
     event says little (generics lag the innovator, and may be a different product), so
     lexical "new" from a generic source becomes "unknown".
  3. Lexical "new" from the innovator's prior label goes to the label judge, using that prior
     version's safety sections (retrieval + citation-verified judge, as in Day 2):
       labeled or related_term_labeled  -> "not_new"
       not_labeled                      -> "new"
       unverified / error               -> "unknown"
     A stricter variant counts only "labeled" as not new (column novelty_strict).

Output: data/processed/pair_novelty_final.csv
Usage: python -m scripts.check_novelty_judge [--limit N]
"""
from __future__ import annotations

import argparse
import csv
import sys
import time
from collections import Counter

from src.config import PROJECT_ROOT
from src.dailymed import DailyMedClient
from src.judge import LabelJudge
from src.labels import Label, chunk_label
from src.llm import LLMClient, LLMError, LLMUnavailable
from src.retrieval import HybridRetriever

PROCESSED = PROJECT_ROOT / "data" / "processed"
PRICE_IN, PRICE_OUT = 4.00, 20.00


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--limit", type=int, help="judge only the first N pairs (trial run)")
    args = ap.parse_args(argv)

    rows = list(csv.DictReader(open(PROCESSED / "pair_novelty.csv", newline="")))
    dm, llm = DailyMedClient(), LLMClient()
    retriever, judge = HybridRetriever(llm=llm), LabelJudge(llm)
    todo = [r for r in rows if r["novelty"] == "new" and r["prior_source"] == "innovator"]
    if args.limit:
        todo = todo[: args.limit]
    todo_ids = {r["pair_id"] for r in todo}
    counts: Counter = Counter()
    t0 = time.time()

    for r in rows:
        r["novelty_lexical"] = r["novelty"]
        r["judge_verdict"] = ""
        if r["novelty"] == "new" and r["prior_source"] == "generic":
            r["novelty"] = "unknown"
            r["final_rule"] = "generic_absence_is_unknown"
        elif r["pair_id"] in todo_ids:
            v = next(x for x in dm.versions(r["prior_setid"]) if x.version == int(r["prior_version"]))
            sections = dm.safety_text(v)
            label = Label(drug=r["drug"], set_id=v.setid, version=str(v.version),
                          effective_time=v.published.strftime("%Y%m%d"), application_number="",
                          brand_name="", manufacturer="", sections=sections)
            chunks = chunk_label(label)
            print(f"[{sum(counts.values()) + 1}/{len(todo)}] {r['drug']} / {r['pt']} "
                  f"(prior label {r['prior_published']})", file=sys.stderr)
            try:
                ret = retriever.retrieve(label, chunks, r["pt"])
                res = judge.judge(r["drug"], r["pt"], [h.chunk for h in ret.hits]) if ret.hits else None
            except LLMUnavailable as exc:
                print(f"LLM unavailable: {exc}", file=sys.stderr)
                return 2
            except LLMError as exc:
                print(f"  LLM error: {exc}", file=sys.stderr)
                res = None
            if res is None or res.unverified:
                r["judge_verdict"] = "unverified" if res else "error"
                r["novelty"] = "unknown"
            else:
                r["judge_verdict"] = res.verdict
                r["novelty"] = "not_new" if res.verdict in ("labeled", "related_term_labeled") else "new"
            r["final_rule"] = "judge_on_prior_label"
            counts[r["judge_verdict"]] += 1
        else:
            r["final_rule"] = "lexical"
        r["novelty_strict"] = ("new" if r["judge_verdict"] == "related_term_labeled" else r["novelty"])

    fields = list(rows[0].keys())
    with open(PROCESSED / "pair_novelty_final.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)
    s = llm.stats
    print(f"judged {len(todo)}: {dict(counts)}")
    print(f"final novelty: {dict(Counter(r['novelty'] for r in rows))}; strict: "
          f"{dict(Counter(r['novelty_strict'] for r in rows))}")
    print(f"LLM calls {s.api_calls} (cache hits {s.cache_hits}); tokens in/out {s.input_tokens:,}/"
          f"{s.output_tokens:,}; approx cost ${s.input_tokens / 1e6 * PRICE_IN + s.output_tokens / 1e6 * PRICE_OUT:.2f}; "
          f"{time.time() - t0:.0f}s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
