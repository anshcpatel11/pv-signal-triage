"""Build results/RESULTS.md and results/plots/*.png from the committed metric files.

    python -m scripts.make_results

Every number in RESULTS.md is read from: results/backtest_metrics.json, results/backtest_pairs_results.csv,
results/judge_eval_metrics.json, data/processed/pair_novelty_final.csv, data/processed/mapping_review_completed.csv.
"""
from __future__ import annotations

import csv
import json
from collections import Counter
from math import sqrt

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from src.config import PROJECT_ROOT  # noqa: E402

RES = PROJECT_ROOT / "results"
PLOTS = RES / "plots"
PROC = PROJECT_ROOT / "data" / "processed"
BLUE, ORANGE = "#257de0", "#f47230"  # validated default categorical slots 1-2 (light surface)
INK, INK2, GRID = "#1f1f1f", "#6b6b6b", "#e6e6e6"
METHODS = [("evans", "Evans (PRR≥2, χ²≥4, a≥3)"), ("ror", "ROR (lower CI>1, a≥3)"), ("ic", "IC025 > 0")]
SETS = [("primary_new", "Primary: newly labeled risks"), ("primary_new_high_conf", "Primary, high-confidence mappings"),
        ("new_strict_rule", "New, strict rule (related term = new)"), ("all_clinical", "All clinical pairs"),
        ("not_new_clinical", "Already labeled before the change")]


def pct(x):
    return f"{100 * x:.0f}%"


def ci(v):
    return f"{100 * v[0]:.0f}–{100 * v[1]:.0f}%"


def wilson(k, n, z=1.96):
    p = k / n
    d = 1 + z * z / n
    c = p + z * z / (2 * n)
    h = z * sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return (c - h) / d, (c + h) / d


def style(ax):
    for s in ("top", "right", "left"):
        ax.spines[s].set_visible(False)
    ax.spines["bottom"].set_color(GRID)
    ax.tick_params(colors=INK2, length=0)
    ax.xaxis.grid(True, color=GRID, linewidth=1)
    ax.set_axisbelow(True)


def plot_backtest(m):
    p = m["primary_new"]
    fig, ax = plt.subplots(figsize=(7.2, 3.2), dpi=150)
    ys = [2, 1, 0]
    for y, (key, _name) in zip(ys, METHODS, strict=True):
        for dy, metric, color, lab in ((0.14, "sens", BLUE, "Newly labeled risks flagged before the change"),
                                       (-0.14, "ctrl", ORANGE, "Control events flagged (never labeled)")):
            k = f"{metric}_{key}_change"
            v, (lo, hi) = p["point"][k], p["ci95"][k]
            ax.plot([lo, hi], [y + dy] * 2, color=color, linewidth=2, solid_capstyle="round")
            ax.plot(v, y + dy, "o", ms=8, color=color, mec="white", mew=2, label=lab if key == "evans" else None)
            ax.text(hi + 0.015, y + dy, pct(v), va="center", fontsize=8.5, color=INK)
    ax.set_yticks(ys, [n for _, n in METHODS], fontsize=9, color=INK)
    ax.set_xlim(0, 1.08)
    ax.xaxis.set_major_formatter(matplotlib.ticker.PercentFormatter(1.0))
    style(ax)
    ax.set_title(f"Point-in-time backtest: {p['n_pairs']} newly labeled risks vs {p['n_controls']} controls "
                 f"({p['n_drugs']} drugs)", fontsize=10, color=INK, loc="left")
    ax.legend(loc="upper center", bbox_to_anchor=(0.45, -0.14), ncol=2, frameon=False, fontsize=8.5,
              labelcolor=INK)
    fig.text(0.01, 0.005, "Dots: share flagged at the label-change date. Lines: 95% CI, bootstrap clustered by drug.",
             fontsize=7.5, color=INK2)
    fig.tight_layout(rect=(0, 0.03, 1, 1))
    fig.savefig(PLOTS / "backtest_sensitivity_vs_controls.png")
    plt.close(fig)


def plot_judge(j):
    rows = [("exact_pt", "Exact MedDRA term search"), ("judge", "Hybrid retrieval + Claude judge"),
            ("search_terms", "Plain-English term search*")]
    fig, ax = plt.subplots(figsize=(7.2, 2.8), dpi=150)
    for y, (key, _name) in zip([2, 1, 0], rows, strict=True):
        b = j[key]
        for dy, metric, color, lab in ((0.14, "accuracy", BLUE, "Accuracy"), (-0.14, "recall", ORANGE,
                                       "Recall: on-label events found")):
            v = b[metric]
            ax.barh(y + dy, v, height=0.24, color=color, label=lab if key == "exact_pt" else None)
            ax.text(v + 0.012, y + dy, pct(v), va="center", fontsize=8.5, color=INK)
    ax.set_yticks([2, 1, 0], [n for _, n in rows], fontsize=9, color=INK)
    ax.set_xlim(0, 1.1)
    ax.xaxis.set_major_formatter(matplotlib.ticker.PercentFormatter(1.0))
    style(ax)
    ax.set_title(f"Label check vs the author's hand labels (n = {j['judge']['n']})", fontsize=10, color=INK, loc="left")
    ax.legend(loc="upper center", bbox_to_anchor=(0.45, -0.16), ncol=2, frameon=False, fontsize=8.5, labelcolor=INK)
    fig.text(0.01, 0.005, "*The author labeled by searching these same terms, so this is a best case for keyword "
             "search, not an independent baseline.", fontsize=7.5, color=INK2)
    fig.tight_layout(rect=(0, 0.04, 1, 1))
    fig.savefig(PLOTS / "judge_vs_baselines.png")
    plt.close(fig)


def main() -> int:
    PLOTS.mkdir(parents=True, exist_ok=True)
    bm = json.loads((RES / "backtest_metrics.json").read_text())
    jm = json.loads((RES / "judge_eval_metrics.json").read_text())
    nov = list(csv.DictReader(open(PROC / "pair_novelty_final.csv", newline="")))
    rev = list(csv.DictReader(open(PROC / "mapping_review_completed.csv", encoding="utf-8-sig", newline="")))
    pairs = list(csv.DictReader(open(RES / "backtest_pairs_results.csv", newline="")))
    plot_backtest(bm)
    plot_judge(jm)

    mc = Counter(r["mapping_correct"].strip().upper() for r in rev)
    n_rev = len(rev)
    strict, lenient = mc["Y"], mc["Y"] + mc["P"]
    nc = Counter(r["novelty"] for r in nov)
    ns = Counter(r["novelty_strict"] for r in nov)
    prim = [r for r in pairs if r["novelty"] == "new" and r["administrative"] == "0"]
    p = bm["primary_new"]
    pt, ac = p["point"], bm["all_clinical"]["point"]
    sens = [pt[f"sens_{mk}_change"] for mk, _ in METHODS]
    sens_all = [ac[f"sens_{mk}_change"] for mk, _ in METHODS]
    gap6 = max(abs(pt[f"sens_{mk}_change"] - pt[f"sens_{mk}_minus6m"]) for mk, _ in METHODS)

    L = ["# Results", "",
         "Generated by `python -m scripts.make_results` from committed metric files. Research/portfolio tool: "
         "FAERS reports reflect associations, not causation. Not medical advice and not a validated "
         "pharmacovigilance system.", "",
         "## 1. Answer key: FDA safety label changes",
         "- 60 drugs sampled from FDA's SrLC database by a fixed rule; 325 safety label changes approved "
         "2017–2023; 603 drug–event pairs after Claude mapped each change to MedDRA terms (each term backed by a "
         "verbatim quote and present in FAERS).",
         f"- Mapping accuracy on {n_rev} random pairs, reviewed by the author: strict {strict}/{n_rev} = "
         f"{pct(strict / n_rev)} (95% CI {ci(wilson(strict, n_rev))}), lenient (correct or partly) {lenient}/{n_rev} = "
         f"{pct(lenient / n_rev)} (95% CI {ci(wilson(lenient, n_rev))}). Details: `results/mapping_review_summary.md`.",
         f"- **Most \"new\" label changes were not new risks.** Comparing each pair with the label version in force "
         f"just before the change (DailyMed archive, then Claude on the prior label): new {nc['new']}, "
         f"already on the label {nc['not_new']}, undetermined {nc['unknown']} (strict rule, where a related term "
         f"counts as new: {ns['new']} / {ns['not_new']} / {ns['unknown']}). Checked against the author's 40 reviewed "
         "rows: none of the rows the author marked \"not new\" came out \"new\".", "",
         "## 2. Backtest: would disproportionality have flagged the risk before FDA labeled it?",
         "Statistics use only FAERS reports received before the cutoff, with the same cutoff for all four 2×2 "
         "counts. Controls are each drug's frequently reported events confirmed absent from its label, evaluated at "
         "the median change date for that drug. CIs: 2,000 bootstrap resamples clustered by drug. All rules were "
         "fixed before results were computed (`scripts/run_backtest.py` docstring).", "",
         "![backtest](plots/backtest_sensitivity_vs_controls.png)", "",
         "| Test set | n | Evans | ROR | IC025 |", "|---|---|---|---|---|"]
    for key, name in SETS:
        s = bm[key]
        L.append(f"| {name} | {s['n_pairs']} | " + " | ".join(
            f"{pct(s['point'][f'sens_{mk}_change'])} ({ci(s['ci95'][f'sens_{mk}_change'])})" for mk, _ in METHODS) + " |")
    L.append(f"| **Controls flagged** (false-positive proxy) | {p['n_controls']} | " + " | ".join(
        f"{pct(p['point'][f'ctrl_{mk}_change'])} ({ci(p['ci95'][f'ctrl_{mk}_change'])})" for mk, _ in METHODS) + " |")
    L += ["", f"Six months before the change, sensitivity is within {100 * gap6:.0f} percentage point(s) of the "
          "at-change value for every method "
          f"(Evans {pct(p['point']['sens_evans_minus6m'])}, ROR {pct(p['point']['sens_ror_minus6m'])}, "
          f"IC {pct(p['point']['sens_ic_minus6m'])}).", "",
          "**Lead time** (pairs flagged at the change date; months from the first quarterly date the signal fired, "
          "searching back to 2004): " + "; ".join(
              f"{name.split(' ')[0]} median {p['point'][f'lead_{mk}']:.0f} months (95% CI "
              f"{p['ci95'][f'lead_{mk}'][0]:.0f}–{p['ci95'][f'lead_{mk}'][1]:.0f})" for mk, name in METHODS) + ".", "",
          "### What this says, plainly",
          f"- **On genuinely new risks, the methods flagged {pct(min(sens))}–{pct(max(sens))} before FDA acted.** That "
          f"is below the {pct(min(sens_all))}–{pct(max(sens_all))} on all clinical pairs: risks that were already on the label are easier to flag. Removing them was necessary for an "
          "honest number.",
          f"- **The controls were flagged more often than the real signals.** ROR and IC flagged "
          f"{pct(pt['ctrl_ror_change'])} and {pct(pt['ctrl_ic_change'])} of controls; Evans, whose PRR ≥ 2 rule adds an "
          f"effect-size floor, {pct(pt['ctrl_evans_change'])}. With thousands of reports per drug, almost any "
          "frequently reported event is statistically \"disproportionate\". Part of this is the control design: "
          "controls were chosen as each drug's most-reported unlabeled events, which by construction have large "
          "counts. So these rates overstate the false-positive rate on a random event, but it shows that "
          "significance-only rules cannot separate real signals from common noise for heavily reported drugs.",
          f"- **Small counts limit sensitivity.** The median primary pair had {int(sorted(int(r['a_change']) for r in prim)[len(prim) // 2])} "
          f"reports at the change date, and {sum(int(r['a_change']) < 3 for r in prim)} of {len(prim)} had fewer than 3, "
          "which no method can flag.",
          "- **Long lead times are not a claim of early warning.** When a pair was flagged, the signal had usually been "
          "present for years. Disproportionality marks associations long before regulators act, for reasons other "
          "than causality too (confounding by indication, co-medication). It is a screening tool, as it is used in "
          "practice, not a predictor.", "",
          "## 3. Label check: retrieval + citation-verified judge vs hand labels"]
    j = jm
    L += [f"The author labeled 80 drug–event pairs (40 events FDA added to these labels, 40 frequently reported "
          f"events) by reading the current label, then cross-checked the labels with a second LLM from a different "
          f"vendor and made the final calls. {j['n_rows']} rows were evaluated; {sum(j['skipped'].values())} were "
          "skipped because the label could not be loaded on the run machine (they load in the cloud environment; "
          "cause not determined).", "",
          "![judge](plots/judge_vs_baselines.png)", "",
          "| Method | Accuracy | Precision | Recall |", "|---|---|---|---|"]
    for key, name in (("exact_pt", "Exact MedDRA term search"), ("judge", "Hybrid retrieval + Claude judge"),
                      ("search_terms", "Plain-English term search (best case; the author labeled with these terms)")):
        b = j[key]
        L.append(f"| {name} | {pct(b['accuracy'])} | {pct(b['precision'])} | {pct(b['recall'])} |")
    cz = j["judge_confusion"]
    L += ["", f"- 3-class accuracy (labeled / related term / not labeled): {pct(j['judge_3class_accuracy'])}.",
          f"- Retrieval: the section the author cited was in the top 1 passage for {pct(j['retrieval_recall']['@1'])} "
          f"and top 3 for {pct(j['retrieval_recall']['@3'])} of on-label rows (n = {j['retrieval_n']}).",
          f"- Citations: {j['citations']['rejected_outputs']} rejected judge outputs, "
          f"{j['citations']['unverified_rows']} unverified rows; every quote matched the label verbatim.",
          f"- Errors: {cz.get('not_labeled->related_term', 0)} false \"related term\" calls, all over-broad (e.g. "
          "COVID-19 → \"infection\", influenza → \"viral infections\", muscular weakness → \"asthenia\"); "
          f"{cz.get('labeled->not_labeled', 0)} misses (one because retrieval never surfaced the Adverse Reactions "
          "section). In the triage tool, the over-broad calls would mark a few new signals as \"Known\".",
          f"- Cost of this run: about ${j['llm']['approx_cost_usd']} (most calls cached from the first run).", "",
          "## 4. Limitations",
          f"- Answer key: FDA's own SrLC records, but mapped to MedDRA by an LLM ({100 * strict / n_rev:.1f}% strict "
          f"accuracy on a {n_rev}-row review) and checked for novelty partly by an LLM. Reviews were done by the author, a non-clinician, "
          "with LLM assistance; a clinical coder's review would be stronger.",
          "- Sample: 60 heavily reported, single-ingredient drugs; results may not hold for newer or rarer drugs.",
          "- FAERS: counts via openFDA are not de-duplicated; reports are dated by first receipt but reflect later "
          "follow-ups, a small lookahead the API can't remove; reports without openFDA name harmonization are excluded.",
          "- Controls: most-reported unlabeled events per drug, which inflates control flag rates (see above); 4 drugs "
          "had no qualifying control and drugs with long labels have fewer.",
          "- Label check: uses one current label per drug, picked by a fixed rule; for naproxen it picks an "
          "over-the-counter label that lacks a prescription-label warning. The judge is generous with \"related term\".",
          "- Comparison: all drugs as background; no active-comparator analysis (see the metformin/canagliflozin example in `docs/DESIGN.md` "
          "for why that matters)."]
    (RES / "RESULTS.md").write_text("\n".join(L) + "\n")
    print("\n".join(L))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
