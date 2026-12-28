"""Point-in-time backtest: would disproportionality have flagged events before FDA labeled them?

Analysis rules (fixed before any backtest statistic was computed; see also
data/processed/DATA_CARD_backtest.md):

Pairs
  - PRIMARY: positive pairs that are clinical terms (not `is_administrative`) AND judged "new"
    by the DailyMed prior-label check, final version (data/processed/pair_novelty_final.csv:
    lexical check, then the label judge on the prior label; related terms count as not new).
  - SENSITIVITY sets: (a) primary restricted to high-confidence mappings; (b) "new" under the
    strict novelty rule (only an exact "labeled" verdict counts as not new); (c) all
    non-administrative pairs regardless of novelty; (d) all 603 pairs; (e) clinical pairs judged
    NOT new (expected to be flagged more often, as a check).
  - CONTROLS: data/processed/backtest_controls.csv. Each control's cutoff is the median change
    date of ALL of its drug's 603 positive pairs, so controls are evaluated at the same point in
    the drug's history as its positives (chosen before novelty results were known).

Cutoffs (reports RECEIVED strictly before the cutoff; same cutoff for all four 2x2 counts)
  - "change": the FDA approval date of the label change.
  - "minus6m": change date minus 6 months (guards against stimulated reporting before approval).

Methods: Evans (PRR>=2, chi2>=4, a>=3), ROR (lower 95% CI > 1, a>=3), IC025 > 0.

Metrics
  - Sensitivity: share of pairs flagged at the cutoff.
  - Lead time: for pairs flagged at the change date, months from the FIRST quarterly cutoff
    (stepping back from the change date to 2004-01-01) at which the method fired, to the change
    date. Lead times are capped by the 2004 start of openFDA's FAERS coverage.
  - Control flag rate: share of controls flagged (approximate false-positive rate; "not labeled"
    is not "not real").
  - 95% CIs: bootstrap resampling DRUGS (clusters), 2,000 resamples, seed 20240101.

Outputs: results/backtest_pairs_results.csv, results/backtest_controls_results.csv,
results/backtest_metrics.json.

Usage: python -m scripts.run_backtest
"""
from __future__ import annotations

import csv
import json
import random
import statistics
import sys
import time
from collections import defaultdict
from datetime import date

from src.backtest import SeriesFAERS, add_months, months_between, quarterly_grid, stats_at
from src.config import PROJECT_ROOT
from src.controls import is_administrative
from src.triage import signal_fires

PROCESSED = PROJECT_ROOT / "data" / "processed"
RESULTS = PROJECT_ROOT / "results"
METHODS = ("evans", "ror", "ic")
CUTOFFS = ("change", "minus6m")
N_BOOT = 2000
SEED = 20240101


def read(name: str) -> list[dict]:
    with open(PROCESSED / name, newline="", encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def evaluate(sf: SeriesFAERS, drug: str, pt: str, change: date, lead: bool) -> dict:
    row: dict = {}
    cut = {"change": change, "minus6m": add_months(change, -6)}
    for label, d in cut.items():
        c, st = stats_at(sf, drug, pt, d)
        row[f"a_{label}"] = c.a
        row[f"drug_total_{label}"] = c.drug_total
        for m in METHODS:
            row[f"{m}_{label}"] = int(bool(st) and signal_fires(st, m))
        if st and label == "change":
            row["prr_change"] = round(st.prr.value, 3) if st.prr and st.prr.value is not None else ""
            row["ic025_change"] = round(st.ic.ic025, 3)
    if lead:
        grid = quarterly_grid(change)
        for m in METHODS:
            first = None
            if row[f"{m}_change"]:
                for d in grid:
                    _, st = stats_at(sf, drug, pt, d)
                    if st and signal_fires(st, m):
                        first = d
                        break
            row[f"{m}_first_crossing"] = first.isoformat() if first else ""
            row[f"{m}_lead_months"] = round(months_between(first, change), 1) if first else ""
    return row


def summarize(pairs: list[dict], controls: list[dict], seed: int = SEED) -> dict:
    """Point estimates and drug-clustered bootstrap CIs."""
    def metrics(ps, cs):
        out = {}
        for m in METHODS:
            for c in CUTOFFS:
                out[f"sens_{m}_{c}"] = sum(p[f"{m}_{c}"] for p in ps) / len(ps) if ps else float("nan")
                out[f"ctrl_{m}_{c}"] = sum(x[f"{m}_{c}"] for x in cs) / len(cs) if cs else float("nan")
            leads = [p[f"{m}_lead_months"] for p in ps if p.get(f"{m}_lead_months") not in ("", None)]
            out[f"lead_{m}"] = statistics.median(leads) if leads else float("nan")
        return out

    point = metrics(pairs, controls)
    by_drug_p, by_drug_c = defaultdict(list), defaultdict(list)
    for p in pairs:
        by_drug_p[p["drug"]].append(p)
    for c in controls:
        by_drug_c[c["drug"]].append(c)
    drugs = sorted(set(by_drug_p) | set(by_drug_c))
    rng = random.Random(seed)
    boots = defaultdict(list)
    for _ in range(N_BOOT):
        pick = [rng.choice(drugs) for _ in drugs]
        ps = [p for d in pick for p in by_drug_p[d]]
        cs = [c for d in pick for c in by_drug_c[d]]
        for k, v in metrics(ps, cs).items():
            if v == v:  # not NaN
                boots[k].append(v)
    ci = {}
    for k, vs in boots.items():
        vs.sort()
        ci[k] = (vs[int(0.025 * len(vs))], vs[int(0.975 * len(vs)) - 1])
    return {"n_pairs": len(pairs), "n_controls": len(controls), "n_drugs": len(drugs),
            "point": point, "ci95": ci}


def main() -> int:
    t0 = time.time()
    sf = SeriesFAERS()
    pairs = read("backtest_pairs.csv")
    novelty = {r["pair_id"]: r for r in read("pair_novelty_final.csv")}
    controls = read("backtest_controls.csv")

    pair_rows = []
    for i, p in enumerate(pairs, 1):
        r = {k: p[k] for k in ("pair_id", "drug", "pt", "change_date", "confidence", "sections")}
        r["administrative"] = int(is_administrative(p["pt"]))
        r["novelty"] = novelty[p["pair_id"]]["novelty"]
        r["novelty_strict"] = novelty[p["pair_id"]]["novelty_strict"]
        r.update(evaluate(sf, p["drug"], p["pt"], date.fromisoformat(p["change_date"]), lead=True))
        pair_rows.append(r)
        if i % 50 == 0:
            print(f"pairs {i}/{len(pairs)} ({sf.faers.n_api_calls} API calls, {time.time() - t0:.0f}s)", file=sys.stderr)

    by_drug_dates = defaultdict(list)
    for p in pairs:
        by_drug_dates[p["drug"]].append(date.fromisoformat(p["change_date"]))
    ctrl_rows = []
    for c in controls:
        ds = sorted(by_drug_dates[c["drug"]])
        cutoff = ds[len(ds) // 2] if len(ds) % 2 else ds[len(ds) // 2 - 1]  # lower median: a real change date
        r = {"control_id": c["control_id"], "drug": c["drug"], "pt": c["pt"], "cutoff": cutoff.isoformat()}
        r.update(evaluate(sf, c["drug"], c["pt"], cutoff, lead=False))
        ctrl_rows.append(r)

    RESULTS.mkdir(exist_ok=True)
    for name, rows in (("backtest_pairs_results.csv", pair_rows), ("backtest_controls_results.csv", ctrl_rows)):
        fields = list(dict.fromkeys(k for r in rows for k in r))
        with open(RESULTS / name, "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=fields)
            w.writeheader()
            w.writerows(rows)

    clinical = [r for r in pair_rows if not r["administrative"]]
    sets = {
        "primary_new": [r for r in clinical if r["novelty"] == "new"],
        "primary_new_high_conf": [r for r in clinical if r["novelty"] == "new" and r["confidence"] == "high"],
        "new_strict_rule": [r for r in clinical if r["novelty_strict"] == "new"],
        "all_clinical": clinical,
        "all_pairs": pair_rows,
        "not_new_clinical": [r for r in clinical if r["novelty"] == "not_new"],
    }
    metrics = {name: summarize(ps, ctrl_rows) for name, ps in sets.items()}
    (RESULTS / "backtest_metrics.json").write_text(json.dumps(metrics, indent=2, default=str))
    for name, mt in metrics.items():
        pt = mt["point"]
        print(f"{name}: n={mt['n_pairs']} | " + " | ".join(
            f"{m}: sens {pt[f'sens_{m}_change']:.0%}/{pt[f'sens_{m}_minus6m']:.0%} "
            f"lead {pt[f'lead_{m}']:.0f}mo ctrl {pt[f'ctrl_{m}_change']:.0%}" for m in METHODS))
    print(f"FAERS API calls {sf.faers.n_api_calls}, cache hits {sf.faers.n_cache_hits}, {time.time() - t0:.0f}s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
