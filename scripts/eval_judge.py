"""Evaluate the retrieval + label judge against the author's hand labels (80 pairs).

    python -m scripts.eval_judge --limit 5   # trial
    python -m scripts.eval_judge             # full run (needs ANTHROPIC_API_KEY in .env)
    python -m scripts.eval_judge --no-llm    # baselines and retrieval without expansion only

Pre-registered (written before any judge output on these 80 pairs was seen):
- Gold = owner_label in data/processed/judge_eval_labels.csv (labeled / related_term / not_labeled),
  judged on the same label the author read: loaded by the set id in the template link (the latest
  openFDA version of that label), not re-selected, so a different cached search can't change it.
- Primary metric: binary accuracy, "on label" (labeled or related_term) vs not_labeled. Also 3-class
  accuracy, and precision/recall for "on label".
- Baselines, same label and same safety sections (boxed warning, warnings, precautions, adverse
  reactions; contraindications excluded, as in the controls):
    exact_pt: the MedDRA PT appears as a phrase (spelling-normalized).
    search_terms: any of the row's plain-English search terms appears. CAVEAT: the author labeled by
      searching these same terms, so this baseline shares the gold's method and is an optimistic
      ceiling for keyword search, not an independent competitor.
- Retrieval: recall@k for k in 1,3,5,8 = share of gold-labeled rows where a top-k chunk comes from
  the author's section (author sections mapped to label sections: Warnings and Precautions ->
  warnings_and_cautions or warnings or precautions).
- Citation stats: judge attempts, rejected outputs, rows left unverified.
- Rows marked "?" by the author are excluded and counted.

Writes results/judge_eval_rows.csv and results/judge_eval_metrics.json; prints a summary.
"""
from __future__ import annotations

import argparse
import csv
import json
import time
from collections import Counter
from pathlib import Path

from src.config import PROJECT_ROOT
from src.controls import LEXICAL_SECTIONS, lexically_labeled, normalize_spelling
from src.judge import LabelJudge
from src.labels import LabelClient, chunk_label
from src.llm import LLMClient
from src.retrieval import HybridRetriever

PROCESSED = PROJECT_ROOT / "data" / "processed"
RESULTS = PROJECT_ROOT / "results"
PRICE_IN, PRICE_OUT = 4.00, 20.00
KS = (1, 3, 5, 8)
SECTION_MAP = {
    "Boxed Warning": {"boxed_warning"},
    "Warnings and Precautions": {"warnings_and_cautions", "warnings", "precautions"},
    "Adverse Reactions": {"adverse_reactions"},
    "Contraindications": {"contraindications"},
}
ON = {"labeled", "related_term"}


def on_label(v: str) -> bool:
    return v in ON or v == "related_term_labeled"


def three_class(v: str) -> str:
    return "related_term" if v == "related_term_labeled" else v


def term_baseline(terms: str, sections: dict[str, str]) -> bool:
    text = " ".join(normalize_spelling(sections.get(s, "")) for s in LEXICAL_SECTIONS)
    return any(len(t.strip()) >= 3 and normalize_spelling(t.strip()) in text for t in terms.split(";"))


def binary_metrics(rows: list[dict], col: str) -> dict:
    tp = sum(1 for r in rows if r[col] and on_label(r["owner_label"]))
    fp = sum(1 for r in rows if r[col] and not on_label(r["owner_label"]))
    fn = sum(1 for r in rows if not r[col] and on_label(r["owner_label"]))
    tn = len(rows) - tp - fp - fn
    return {"n": len(rows), "accuracy": (tp + tn) / len(rows) if rows else None,
            "precision": tp / (tp + fp) if tp + fp else None, "recall": tp / (tp + fn) if tp + fn else None,
            "tp": tp, "fp": fp, "fn": fn, "tn": tn}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--limit", type=int)
    ap.add_argument("--no-llm", action="store_true")
    args = ap.parse_args(argv)

    gold = list(csv.DictReader(open(PROCESSED / "judge_eval_labels.csv", encoding="utf-8-sig", newline="")))
    if args.limit:
        gold = gold[: args.limit]
    labels = LabelClient()
    llm = None if args.no_llm else LLMClient()
    retriever = HybridRetriever(llm=llm)
    judge = LabelJudge(llm) if llm else None
    out, skipped = [], Counter()
    t0 = time.time()

    for i, g in enumerate(gold, 1):
        print(f"[{i}/{len(gold)}] {g['eval_id']} {g['drug']} / {g['event_pt']}", flush=True)
        if g["owner_label"].strip() not in ("labeled", "related_term", "not_labeled"):
            skipped["owner_unsure"] += 1
            continue
        set_id = g["dailymed_link"].split("setid=")[-1].strip()
        lab = labels.get_label_by_set_id(g["drug"], set_id)  # the exact label the author labeled
        if lab is None or lab.set_id != set_id:
            skipped["label_mismatch"] += 1
            continue
        chunks = chunk_label(lab)
        row = {k: g[k] for k in ("eval_id", "drug", "event_pt", "owner_label", "owner_section")}
        row["exact_pt"] = lexically_labeled(g["event_pt"], lab.sections)
        row["search_terms"] = term_baseline(g["search_terms"], lab.sections)
        res = retriever.retrieve(lab, chunks, g["event_pt"], k=max(KS), expand=llm is not None)
        gold_secs = SECTION_MAP.get(g["owner_section"], set())
        for k in KS:
            row[f"hit@{k}"] = any(h.chunk.section in gold_secs for h in res.hits[:k]) if gold_secs else ""
        if judge:
            jr = judge.judge(g["drug"], g["event_pt"], [h.chunk for h in res.hits])
            row.update(judge_verdict=jr.verdict, judge=jr.is_labeled, judge_unverified=jr.unverified,
                       judge_attempts=jr.attempts, judge_rejections=len(jr.rejections),
                       judge_quotes=" | ".join(q.text for q in jr.quotes)[:600], judge_rationale=jr.rationale)
        out.append(row)

    RESULTS.mkdir(exist_ok=True)
    fields = list(dict.fromkeys(k for r in out for k in r))
    with open(RESULTS / "judge_eval_rows.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(out)

    m = {"n_rows": len(out), "skipped": dict(skipped),
         "gold_counts": dict(Counter(r["owner_label"] for r in out)),
         "exact_pt": binary_metrics(out, "exact_pt"), "search_terms": binary_metrics(out, "search_terms")}
    on_rows = [r for r in out if r["owner_section"] in SECTION_MAP]
    m["retrieval_recall"] = {f"@{k}": sum(bool(r[f"hit@{k}"]) for r in on_rows) / len(on_rows) if on_rows else None
                             for k in KS}
    m["retrieval_n"] = len(on_rows)
    if judge:
        m["judge"] = binary_metrics(out, "judge")
        m["judge_3class_accuracy"] = sum(three_class(r["judge_verdict"]) == r["owner_label"] for r in out) / len(out)
        m["judge_confusion"] = dict(Counter(f"{r['owner_label']}->{three_class(r['judge_verdict'])}" for r in out))
        m["citations"] = {"rows_with_rejected_output": sum(r["judge_rejections"] > 0 for r in out),
                          "rejected_outputs": sum(r["judge_rejections"] for r in out),
                          "unverified_rows": sum(bool(r["judge_unverified"]) for r in out)}
        s = llm.stats
        m["llm"] = {"api_calls": s.api_calls, "cache_hits": s.cache_hits, "input_tokens": s.input_tokens,
                    "output_tokens": s.output_tokens,
                    "approx_cost_usd": round(s.input_tokens / 1e6 * PRICE_IN + s.output_tokens / 1e6 * PRICE_OUT, 2)}
    (RESULTS / "judge_eval_metrics.json").write_text(json.dumps(m, indent=1))

    def pct(x):
        return "n/a" if x is None else f"{100 * x:.0f}%"
    print(f"rows {len(out)}; skipped {dict(skipped)}; gold {m['gold_counts']}")
    for name in ("exact_pt", "search_terms", "judge"):
        if name in m:
            b = m[name]
            print(f"{name}: accuracy {pct(b['accuracy'])}, precision {pct(b['precision'])}, recall {pct(b['recall'])} "
                  f"(tp {b['tp']} fp {b['fp']} fn {b['fn']} tn {b['tn']})")
    print("retrieval recall (gold section in top k): " + ", ".join(f"{k} {pct(v)}" for k, v in m["retrieval_recall"].items()))
    if judge:
        print(f"judge 3-class accuracy {pct(m['judge_3class_accuracy'])}; citations {m['citations']}")
        print(f"LLM calls {m['llm']['api_calls']} (cache hits {m['llm']['cache_hits']}); approx cost ${m['llm']['approx_cost_usd']}; "
              f"{time.time() - t0:.0f}s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
