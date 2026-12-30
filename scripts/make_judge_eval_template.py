"""Build the hand-labeling template for the label-judge (RAG) evaluation.

80 (drug, event) pairs, seeded so the sample can't be re-drawn:
  - 40 "positive": random clinical (non-administrative) backtest pairs. FDA added these to the
    label in 2017-2023, so they are usually labeled now, but not always in the same words.
  - 40 "frequent": random non-administrative candidates from control_candidates.csv, drawn from
    ALL candidates regardless of which filter or judge step they reached, so the sample is not
    shaped by the judge being evaluated. Excludes PTs mapped for that drug.

The author labels each pair against the drug's CURRENT label (the same label the judge reads,
linked on DailyMed by its set id): labeled / related_term / not_labeled, and the section where
the evidence is. Output: data/processed/judge_eval_template.csv (to label) and
judge_eval_key.csv (each row's source, kept separate).

Usage: python -m scripts.make_judge_eval_template
"""
from __future__ import annotations

import csv
import random

from src.config import PROJECT_ROOT
from src.controls import is_administrative
from src.labels import LabelClient

PROCESSED = PROJECT_ROOT / "data" / "processed"
SEED = 20260101
N_EACH = 40


def main() -> int:
    rng = random.Random(SEED)
    pairs = [p for p in csv.DictReader(open(PROCESSED / "backtest_pairs.csv")) if not is_administrative(p["pt"])]
    mapped = {(m["drug"], m["pt"].upper()) for m in csv.DictReader(open(PROCESSED / "srlc_pt_mappings.csv"))}
    cands = [c for c in csv.DictReader(open(PROCESSED / "control_candidates.csv"))
             if not is_administrative(c["pt"]) and (c["drug"], c["pt"].upper()) not in mapped]
    picks = [("positive", p["drug"], p["pt"]) for p in rng.sample(pairs, N_EACH)]
    picks += [("frequent", c["drug"], c["pt"].capitalize()) for c in rng.sample(cands, N_EACH)]
    rng.shuffle(picks)  # so the source isn't obvious from the order

    labels = LabelClient()
    rows = []
    for i, (source, drug, pt) in enumerate(picks, 1):
        lab = labels.get_label(drug)
        rows.append({
            "eval_id": f"E{i:03d}", "drug": drug, "event_pt": pt,
            "label_brand": lab.brand_name if lab else "", "label_effective": lab.effective_date if lab else "",
            "dailymed_link": f"https://dailymed.nlm.nih.gov/dailymed/drugInfo.cfm?setid={lab.set_id}" if lab else "",
            "owner_label": "", "owner_section": "", "owner_notes": "", "_source": source,
        })
    # The source (positive / frequent) is kept out of the template so it can't steer the labels.
    with open(PROCESSED / "judge_eval_template.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=[k for k in rows[0] if k != "_source"], extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
    with open(PROCESSED / "judge_eval_key.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["eval_id", "source"])
        w.writeheader()
        w.writerows({"eval_id": r["eval_id"], "source": r["_source"]} for r in rows)
    print(f"wrote {len(rows)} rows to {PROCESSED / 'judge_eval_template.csv'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
