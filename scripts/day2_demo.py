"""Day 2 end-to-end demo: triage a fixed set of well-known drug-event pairs.

    python -m scripts.day2_demo             # full run (needs ANTHROPIC_API_KEY in .env)
    python -m scripts.day2_demo --no-llm    # stats + retrieval only, no LLM calls

Writes results/day2_triage_demo.md and prints it. All LLM responses are cached in
data/cache/llm.sqlite, so a rerun costs nothing.
"""
from __future__ import annotations

import argparse
import logging
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

from src.config import PROJECT_ROOT
from src.labels import SECTION_TITLES
from src.llm import LLMClient, LLMUnavailable
from src.triage import CAVEATS, Triage

# (drug, MedDRA PT, what we expect and why). Expectations are written before running, from
# reading the current labels by hand; the run reports what actually happened.
PAIRS = [
    ("METFORMIN HYDROCHLORIDE", "Lactic acidosis", "labeled (boxed warning)"),
    ("ATORVASTATIN CALCIUM", "Rhabdomyolysis", "labeled (Warnings and Precautions 5.1)"),
    ("CANAGLIFLOZIN", "Diabetic ketoacidosis", "labeled (Warnings and Precautions)"),
    ("ATORVASTATIN CALCIUM", "Drug-induced liver injury", "related term (label says hepatic failure / liver enzyme abnormalities)"),
    ("METFORMIN HYDROCHLORIDE", "Diabetic ketoacidosis", "not labeled: DKA appears only as a contraindication"),
    ("ATORVASTATIN CALCIUM", "Amyotrophic lateral sclerosis", "plausibly not labeled"),
]


def fmt_result(i: int, expected: str, res) -> str:
    out = [f"## {i}. {res.drug} / {res.event}", "",
           f"**Verdict: {res.verdict}**  ",
           f"Expected label status (written before the run): {expected}  ",
           f"Judge label status: `{res.label_status}`", "", "```", res.summary, "```"]
    if res.judge is not None:
        out += ["", f"Judge rationale: {res.judge.rationale}  ",
                f"Judge attempts: {res.judge.attempts}; rejected outputs: {len(res.judge.rejections)}"]
        for r in res.judge.rejections:
            out.append(f"- rejected (attempt {r['attempt']}): " + "; ".join(r["problems"]))
    if res.retrieval is not None:
        out += ["", f"Retrieval queries ({'with' if res.retrieval.expansion_used else 'without'} LLM expansion): "
                + ", ".join(f"`{q}`" for q in res.retrieval.queries), "",
                "| # | RRF score | BM25 rank | Dense rank | Section | Passage (start) |", "|---|---|---|---|---|---|"]
        for j, h in enumerate(res.retrieval.hits, 1):
            snippet = h.chunk.text[:110].replace("|", "/")
            out.append(f"| {j} | {h.score:.4f} | {h.bm25_best_rank or '-'} | {h.dense_best_rank or '-'} | "
                       f"{SECTION_TITLES.get(h.chunk.section, h.chunk.section)} | {snippet}... |")
    if res.notes:
        out += ["", "Notes:"] + [f"- {n}" for n in res.notes]
    return "\n".join(out)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-llm", action="store_true", help="skip query expansion and the judge")
    ap.add_argument("--out", default=str(PROJECT_ROOT / "results" / "day2_triage_demo.md"))
    args = ap.parse_args(argv)
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(name)s: %(message)s")
    logging.getLogger("chromadb").setLevel(logging.ERROR)

    llm = None
    if not args.no_llm:
        llm = LLMClient()
        try:
            _ = llm.client  # credential check only; never prints the key
        except LLMUnavailable as exc:
            print(f"error: {exc}. Add ANTHROPIC_API_KEY to .env, or run with --no-llm.", file=sys.stderr)
            return 1
        print(f"Using model {llm.model}", file=sys.stderr)

    triage = Triage(llm=llm)
    sections = []
    t0 = time.time()
    for i, (drug, event, expected) in enumerate(PAIRS, 1):
        print(f"[{i}/{len(PAIRS)}] {drug} / {event} ...", file=sys.stderr)
        res = triage.run(drug, event)
        sections.append(fmt_result(i, expected, res))

    header = ["# Day 2 triage demo", "",
              f"Generated {datetime.now(timezone.utc):%Y-%m-%d %H:%M} UTC by `python -m scripts.day2_demo"
              f"{' --no-llm' if args.no_llm else ''}` in {time.time() - t0:.0f}s.  ",
              f"LLM: {llm.model if llm else 'none'}; signal criterion: Evans (PRR>=2, chi2>=4, a>=3); "
              f"statistics use all FAERS reports to date; labels are current openFDA labels.", ""]
    if llm:
        s = llm.stats
        header += [f"LLM calls this run: {s.api_calls} (cache hits {s.cache_hits}); tokens in/out "
                   f"{s.input_tokens:,}/{s.output_tokens:,}; by purpose {s.by_purpose}.", ""]
    footer = ["", "## Caveats", ""] + [f"- {c}" for c in CAVEATS]
    text = "\n".join(header + ["\n\n".join(sections)] + footer) + "\n"
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text(text)
    print(text)
    print(f"Saved to {args.out}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
