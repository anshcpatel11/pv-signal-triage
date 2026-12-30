# PV Signal Triage

[![tests](https://github.com/anshcpatel11/pv-signal-triage/actions/workflows/tests.yml/badge.svg)](https://github.com/anshcpatel11/pv-signal-triage/actions/workflows/tests.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

**Live demo:** [pv-signal-triage.streamlit.app](https://pv-signal-triage.streamlit.app/) (the label check is capped per
visitor session; the app sleeps after a few days without visitors and wakes on the first click).

A pharmacovigilance signal-triage system. Give it a drug and an adverse event, and it answers two questions:

1. **Is this pair reported unusually often?** FAERS disproportionality statistics (PRR, ROR, Bayesian IC).
2. **Is it already on the FDA label?** Hybrid retrieval over the current label plus an LLM judge whose every
   quote is checked word for word against the label text.

It combines them into a triage verdict, and it is evaluated with a **point-in-time backtest** against real FDA
safety label changes, using only the reports that existed before each change.

> **Disclaimer:** Research/portfolio tool. FAERS reports reflect associations, not causation. Not medical advice
> and not a validated pharmacovigilance system.

## Results at a glance

- **Answer key from FDA's own records:** 325 safety label changes (2017–2023) mapped to 603 drug–event pairs.
  Checking each against the label in force just before the change showed only **96 were genuinely new risks**.
- **Label check:** hybrid retrieval + Claude judge reached **89% accuracy and 96% recall**, against 64% and 55%
  for exact-term search, on 76 hand-labeled pairs. **0 quotes failed verification.**
- **Backtest (no lookahead):** disproportionality flagged **26%–40%** of new risks before FDA acted, but also
  49% (Evans) to 97% (ROR, IC) of never-labeled controls. Statistics alone can't triage signals for heavily
  reported drugs, which is why the label check exists.

## Why it matters

Drug safety teams screen thousands of drug–event pairs from spontaneous reports. Most statistical "signals" are
already known risks or noise, so the expensive step is triage: separating a potentially new risk from one that
is already on the label. This project automates that first pass and, more importantly, measures honestly how
well it would have worked in the past.

## Architecture

```
            ┌─────────────────────┐
drug, event │  FAERS client       │  openFDA count queries (a, a+b, a+c, N), SQLite cache,
──────────▶ │  + 2x2 builder      │  optional as-of cutoff applied to all four counts
            └─────────┬───────────┘
                      ▼
            ┌─────────────────────┐
            │ Disproportionality  │  PRR + CI, ROR + CI, Yates χ², IC (BCPNN) + IC025
            │ + signal rule       │  Evans (PRR≥2, χ²≥4, a≥3) by default; ROR, IC025>0
            └─────────┬───────────┘
                      ▼
            ┌─────────────────────┐
            │ Label retrieval     │  current FDA label, section-aware chunks; BM25 + MiniLM
            │                     │  embeddings (Chroma) fused with reciprocal rank fusion;
            │                     │  LLM query expansion (MedDRA term ↔ label wording)
            └─────────┬───────────┘
                      ▼
            ┌─────────────────────┐
            │ Label judge         │  labeled / related term / not labeled, with quotes;
            │ + citation verifier │  any quote not found verbatim → output rejected, retried
            └─────────┬───────────┘
                      ▼
   Verdict: Known (labeled) | Potential new signal | No signal detected | Insufficient data
            (| Signal, label status unknown) + stats table + cited evidence + caveats
```

The summary is built from a template using only computed numbers and verified quotes; no LLM free text reaches
the user. Code: `src/faers.py`, `src/disproportionality.py`, `src/labels.py`, `src/retrieval.py`,
`src/judge.py`, `src/triage.py`, `app.py`.

## Engineering highlights

- **No lookahead, enforced in code:** point-in-time counts come from daily `receivedate` series and are tested
  against direct openFDA queries; all four 2×2 counts share one cutoff.
- **Hallucination-proof citations:** the judge's quotes are checked verbatim against the label; any miss rejects
  the output. No LLM free text reaches the user.
- **Pre-registered analysis rules:** test sets, thresholds and the drug-clustered bootstrap were fixed before
  results were computed; every later change is recorded with its reason in [`docs/DESIGN.md`](docs/DESIGN.md).
- **Reproducible:** every API and LLM response is cached; `scripts/check_consistency.py` re-runs the backtest,
  regenerates the write-up and checks that every number in this README matches it.
- **Tested:** statistics against independent reference values, adversarial cases for the citation verifier, an
  app smoke test; CI runs the offline suite and a linter on every push.

## Run it locally

Python 3.12.

```bash
python -m pip install -r requirements.txt
cp .env.example .env    # then add your keys to .env (never commit it)
python -m streamlit run app.py
```

- `OPENFDA_API_KEY` is optional (without it openFDA allows 1,000 requests a day).
- `ANTHROPIC_API_KEY` enables query expansion and the label judge. Without it the app still computes the
  statistics and retrieves label passages, and shows the label status as not checked.

Command line and tests:

```bash
python -m src.signal "CANAGLIFLOZIN" "Diabetic ketoacidosis" --as-of 2014-06-01
pytest -m "not integration and not llm"   # offline tests
pytest                                    # includes live openFDA and Claude tests
```

Every API and LLM response is cached in `data/cache/` (gitignored), so reruns are free and reproducible.

## Evaluation

Full write-up with plots: [`results/RESULTS.md`](results/RESULTS.md); headline numbers:
[`results/RESUME_NUMBERS.md`](results/RESUME_NUMBERS.md). All numbers below are copied from it, and
it is generated by `python -m scripts.make_results` from committed outputs. Analysis rules were written down
before results were computed.

**Answer key.** 60 drugs sampled from FDA's Drug Safety-related Labeling Changes (SrLC) database by a fixed rule;
325 safety label changes approved 2017–2023, mapped by an LLM to 603 drug–event pairs (each MedDRA term backed by
a verbatim quote from the text FDA added). A 40-row review by the author put mapping accuracy at 82% strict
(95% CI 68–91%) and 95% lenient.

**Most label changes were not new risks.** Checking each pair against the label version in force just before
the change (DailyMed archive) found 96 genuinely new risks, 412 already on the label and 95 undetermined. The
primary analysis uses only the new ones; keeping the others would inflate sensitivity.

![Backtest: sensitivity on new risks vs control flag rate](results/plots/backtest_sensitivity_vs_controls.png)

**Backtest** (no lookahead: only FAERS reports received before the cutoff, same cutoff for all four counts;
CIs from a bootstrap clustered by drug):

| | n | Evans | ROR | IC025 |
|---|---|---|---|---|
| Newly labeled risks flagged by the change date | 92 | 26% (17–40%) | 40% (29–59%) | 38% (27–56%) |
| All clinical pairs (incl. already-labeled) | 578 | 48% (40–58%) | 65% (56–73%) | 64% (56–72%) |
| Controls flagged (frequent, never-labeled events) | 119 | 49% (37–60%) | 97% (93–99%) | 97% (93–99%) |

The plain reading: on genuinely new risks, disproportionality flagged 26%–40% before FDA acted, and it flagged
the controls more often than the real signals. With thousands of reports per drug, significance-only rules (ROR,
IC) flag almost any frequent event; Evans's PRR ≥ 2 floor halves that. The controls were each drug's
most-reported unlabeled events, which inflates their flag rate, but the result still shows why statistics alone
can't triage signals for heavily reported drugs. Flagged pairs had usually been disproportionate for years
(median lead about 10 years), which reflects long-standing weak associations in old drugs, not early warning.

**Label check** against the author's hand labels on 76 drug–event pairs:

| Method | Accuracy | Precision | Recall |
|---|---|---|---|
| Exact MedDRA term search | 64% | 94% | 55% |
| Hybrid retrieval + Claude judge | 89% | 90% | 96% |

Zero quotes failed verification. The judge's main error is being too generous with "related term" (6 of 76,
e.g. COVID-19 → "infection").

## Limitations

- **FAERS is spontaneous reporting:** under-reporting, duplicates, missing data, and **associations, not
  causation**.
- **Confounding by indication, stimulated (notoriety) reporting and masking.** The cutoff design limits
  stimulated reporting in the backtest but not in live use. There is no active-comparator analysis.
- **PT-level analysis splits related terms** (e.g. "hepatic failure" vs "drug-induced liver injury"); grouping
  clinically related terms is future work.
- **Count-based API queries can't fully de-duplicate reports.** Reports are dated by first receipt but reflect
  later follow-ups, a small lookahead the API can't remove.
- **Reports without openFDA drug-name harmonization are excluded.**
- **Evaluation:** the answer key was mapped to MedDRA by an LLM and reviewed by the author, a non-clinician,
  with LLM assistance; a clinical coder's review would be stronger. The sample is 60 heavily reported,
  single-ingredient drugs. The label check uses one current label per drug, picked by a fixed rule (for naproxen
  it picks an over-the-counter label).
- **Not medical advice and not a validated pharmacovigilance system.** This is a portfolio research tool.

## Reproducing the results

Each step reads the previous step's committed output, so any step can be rerun on its own. LLM steps need
`ANTHROPIC_API_KEY`; every response is cached, so reruns are free.

| Step | Command | LLM cost (first run) |
|---|---|---|
| Choose the drug sample | `python -m scripts.select_srlc_drugs` | none |
| Parse saved SrLC pages | `python -m scripts.parse_srlc_pages` | none |
| Map added text to MedDRA terms | `python -m scripts.map_changes_to_pt` | about $3 |
| Build controls | `python -m scripts.build_controls` | about $5 |
| Novelty check on prior labels | `python -m scripts.check_novelty`, then `python -m scripts.check_novelty_judge` | about $5 |
| Backtest | `python -m scripts.run_backtest` | none |
| Label-check evaluation | `python -m scripts.eval_judge` | about $1.50 |
| Write-up, plots, consistency check | `python -m scripts.make_results`, `python -m scripts.check_consistency` | none |

The SrLC pages themselves can't be downloaded automatically (the site blocks bots); the drug list and links are
in [`data/processed/srlc_drug_sample_checklist.md`](data/processed/srlc_drug_sample_checklist.md). Every dataset
has a data card: [`data/processed/DATA_CARD_backtest.md`](data/processed/DATA_CARD_backtest.md).

## Repository layout

```
src/        FAERS client, statistics, labels, retrieval, judge, triage, backtest engine
scripts/    answer-key pipeline, evaluations, results write-up
tests/      unit tests (reference values, citation verifier, no-lookahead) + live API tests
data/       processed datasets with data cards (raw downloads and caches are gitignored)
results/    metrics, per-pair results, plots, RESULTS.md
docs/       DESIGN.md (architecture, evaluation design, decisions), PV_PRIMER.md, OPENFDA_NOTES.md
app.py      Streamlit app
```

## How it was built

Python, requests, pandas, NumPy, SciPy, Chroma, rank-bm25, the Anthropic API (Claude), Streamlit, pytest,
GitHub Actions.

Built with Claude Code as a pair programmer, which wrote most of the code. The author set the project's rules,
made or approved every design and evaluation decision, did the manual reviews and checked the results. The
engineering standards the work followed (no lookahead, no unverified numbers, pre-registered analysis rules)
are in [`CLAUDE.md`](CLAUDE.md); the design and the decisions made along the way are in
[`docs/DESIGN.md`](docs/DESIGN.md).

MIT License.
