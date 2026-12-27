"""Build the backtest's control (negative) pairs.

Runs on the owner's machine (the label judge needs the Anthropic key). All responses are cached.

For each drug in the backtest (drugs with at least one positive pair in backtest_pairs.csv):
  1. Candidates = the drug's most frequently reported FAERS reactions (top 100 PTs), counting
     reports received before 2024-01-01, the end of the SrLC window.
  2. Drop administrative/process terms (src/controls.py: is_administrative), and any PT the
     mapping step produced for this drug, whatever its status (srlc_pt_mappings.csv).
  3. Drop PTs whose words appear in a safety section of the drug's CURRENT label (lexical match
     with British/American spelling normalized; contraindications excluded).
  4. Go down the remaining list in frequency order and run the Day 2 retrieval + label judge.
     A PT becomes a control only if the judge says "not_labeled" with verified citations.
     Stop at K=3 controls per drug, or after 6 judged candidates (caps LLM cost).

Not on the current label => not added to it in 2017-2023, assuming no labeled event was later
removed (rare). Controls are approximate negatives: "not labeled" does not mean "not real".

Output: data/processed/backtest_controls.csv and data/processed/control_candidates.csv (every
candidate with the step that kept or dropped it).

Usage: python -m scripts.build_controls [--drugs N]
"""
from __future__ import annotations

import argparse
import csv
import sys
import time
from collections import Counter, defaultdict

from src.config import PROJECT_ROOT
from src.controls import is_administrative, lexically_labeled
from src.faers import DRUG_FIELD, HARMONIZED_FILTER, FAERSClient, _phrase, build_search
from src.judge import LabelJudge
from src.labels import LabelClient, chunk_label
from src.llm import LLMClient, LLMError, LLMUnavailable
from src.retrieval import HybridRetriever

PROCESSED = PROJECT_ROOT / "data" / "processed"
CANDIDATE_RECEIVED_BEFORE = "20231231"  # inclusive upper bound = received before 2024-01-01
TOP_N = 100
K = 3
MAX_JUDGED = 6
PRICE_IN, PRICE_OUT = 4.00, 20.00


def read_csv(name: str) -> list[dict]:
    with open(PROCESSED / name, newline="") as f:
        return list(csv.DictReader(f))


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--drugs", type=int, help="only the first N drugs (for a trial run)")
    args = ap.parse_args(argv)

    pairs = read_csv("backtest_pairs.csv")
    mapped: dict[str, set[str]] = defaultdict(set)
    for m in read_csv("srlc_pt_mappings.csv"):
        mapped[m["drug"]].add(m["pt"].upper())
    drugs = sorted({p["drug"] for p in pairs})
    if args.drugs:
        drugs = drugs[: args.drugs]

    faers, labels, llm = FAERSClient(), LabelClient(), LLMClient()
    retriever, judge = HybridRetriever(llm=llm), LabelJudge(llm)
    candidates_out: list[dict] = []
    controls: list[dict] = []
    counts: Counter = Counter()
    t0 = time.time()

    for di, drug in enumerate(drugs, 1):
        label = labels.get_label(drug)
        if label is None:
            counts["drugs_no_label"] += 1
            print(f"[{di}/{len(drugs)}] {drug}: no label found, skipped", file=sys.stderr)
            continue
        chunks = chunk_label(label)
        search = build_search(_phrase(DRUG_FIELD, drug), HARMONIZED_FILTER,
                              f"receivedate:[19000101 TO {CANDIDATE_RECEIVED_BEFORE}]")
        top = faers.top_terms(search, limit=TOP_N)
        n_judged = n_controls = 0
        for rank, (pt, n) in enumerate(top, 1):
            row = {"drug": drug, "pt": pt, "faers_reports_before_2024": n, "rank": rank,
                   "label_set_id": label.set_id, "label_effective": label.effective_date}
            if is_administrative(pt):
                row["step"] = "dropped_administrative"
            elif pt.upper() in mapped[drug]:
                row["step"] = "dropped_in_srlc_mapping"
            elif lexically_labeled(pt, label.sections):
                row["step"] = "dropped_lexical_label_match"
            elif n_controls >= K or n_judged >= MAX_JUDGED:
                row["step"] = "not_needed"
            else:
                n_judged += 1
                try:
                    ret = retriever.retrieve(label, chunks, pt)
                    if not ret.hits:
                        row["step"] = "dropped_no_safety_sections"
                    else:
                        res = judge.judge(drug, pt, [h.chunk for h in ret.hits])
                        row["judge_verdict"] = "unverified" if res.unverified else res.verdict
                        if res.verdict == "not_labeled" and not res.unverified:
                            row["step"] = "control"
                            n_controls += 1
                            controls.append({**row, "judge_rationale": res.rationale})
                        else:
                            row["step"] = "dropped_judge"
                except LLMUnavailable as exc:
                    print(f"LLM unavailable: {exc}", file=sys.stderr)
                    return 2
                except LLMError as exc:
                    row["step"] = "dropped_llm_error"
                    print(f"  LLM error on {drug} / {pt}: {exc}", file=sys.stderr)
            counts[row["step"]] += 1
            candidates_out.append(row)
        counts["drugs_with_k_controls" if n_controls >= K else "drugs_with_fewer_than_k"] += 1
        print(f"[{di}/{len(drugs)}] {drug}: {n_controls} controls from {n_judged} judged", file=sys.stderr)

    for i, c in enumerate(controls, 1):
        c["control_id"] = f"N{i:04d}"
    cand_fields = ["drug", "pt", "rank", "faers_reports_before_2024", "step", "judge_verdict",
                   "label_set_id", "label_effective"]
    with open(PROCESSED / "control_candidates.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cand_fields, extrasaction="ignore")
        w.writeheader()
        w.writerows(candidates_out)
    with open(PROCESSED / "backtest_controls.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["control_id", "drug", "pt", "rank", "faers_reports_before_2024",
                                          "label_set_id", "label_effective", "judge_rationale"],
                           extrasaction="ignore")
        w.writeheader()
        w.writerows(controls)

    s = llm.stats
    print(f"drugs {len(drugs)}; controls {len(controls)}; " + "; ".join(f"{k} {v}" for k, v in sorted(counts.items())))
    print(f"LLM calls {s.api_calls} (cache hits {s.cache_hits}); tokens in/out {s.input_tokens:,}/"
          f"{s.output_tokens:,}; approx cost ${s.input_tokens / 1e6 * PRICE_IN + s.output_tokens / 1e6 * PRICE_OUT:.2f}; "
          f"{time.time() - t0:.0f}s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
