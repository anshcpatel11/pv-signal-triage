# Design

How the system works, how it is evaluated, and why it is built the way it is. Results are in
[`results/RESULTS.md`](../results/RESULTS.md); formulas and reference values are in
[`PV_PRIMER.md`](PV_PRIMER.md); API behavior checked against the live services is in
[`OPENFDA_NOTES.md`](OPENFDA_NOTES.md).

## 1. Problem

Given a **drug** and an **adverse event**, answer the question drug safety teams ask every day:

> *Is this a real safety signal, and is it already on the drug's label?*

A statistically disproportionate pair that is already labeled is a known risk; one that is not
labeled is a candidate for review. Getting that split right is the expensive, manual part of signal
triage.

## 2. Data sources (all public)

| Source | Use |
|---|---|
| openFDA `drug/event` (FAERS) | Report counts for the 2×2 table, with `receivedate` filters for point-in-time statistics |
| openFDA `drug/label` | Current label sections: boxed warning, warnings and precautions, adverse reactions (contraindications are read but never count as labeling) |
| FDA Drug Safety-related Labeling Changes (SrLC) | Ground truth: dated, section-level safety label changes, 2016 onward |
| DailyMed SPL archive (NLM) | Every past version of a label, used to check whether a "new" event was already on the label before the change |

Field choices: drugs are matched on the harmonized `patient.drug.openfda.generic_name.exact`,
events on `patient.reaction.reactionmeddrapt.exact` (MedDRA Preferred Terms). All four 2×2 counts
come from the same background population: reports with at least one harmonized drug name.

## 3. Architecture

```
drug, event ──▶ FAERS client ──▶ Disproportionality ──▶ Label retrieval ──▶ Label judge ──▶ Verdict
                (4 count queries,  (PRR, ROR + CIs,      (section-aware      (labeled /       + stats
                 as-of cutoff,      Yates χ², IC025;     chunks, BM25 +       related term /   + verified
                 SQLite cache)      Evans / ROR / IC     MiniLM, RRF, LLM     not labeled,     quotes
                                    signal rules)        query expansion)     quotes verified)  + caveats
```

| Module | Responsibility |
|---|---|
| `src/faers.py` | openFDA count queries, as-of cutoff applied to all four counts, on-disk cache, 429 backoff, apostrophe handling |
| `src/disproportionality.py` | PRR and ROR with 95% CIs, Yates χ², BCPNN information component with IC025/IC975, signal rules |
| `src/labels.py` | Label selection rule (newest innovator NDA/BLA label, generics as fallback) and section-aware chunking |
| `src/retrieval.py` | Hybrid retrieval: BM25 and MiniLM embeddings (Chroma) fused with reciprocal rank fusion |
| `src/judge.py` | LLM query expansion and the label judge, with structured output and a citation verifier |
| `src/triage.py` | Verdict logic and a template summary built only from computed numbers and verified quotes |
| `src/backtest.py` | Point-in-time engine on daily `receivedate` series, checked against direct count queries |
| `src/srlc.py`, `src/dailymed.py`, `src/controls.py` | Answer-key parsing, prior-label lookup, control selection |
| `app.py` | Streamlit interface, with a per-session cap on label checks |

**Verdicts.** Known (labeled) · Potential new signal · No signal detected · Insufficient data
(fewer than 3 reports) · Signal, label status unknown (the label could not be checked, so the pair is
never called "new").

**Citation verification.** Every quote the judge returns must appear word for word (after whitespace
and typography normalization, minimum 12 characters) in the label text it was given. A response with
any unverified quote is rejected and retried once with feedback; if it fails again, the pair is
treated as not labeled and flagged for manual review. No LLM free text reaches the user.

## 4. Evaluation design

### A. Point-in-time backtest

1. **Answer key.** 60 heavily reported single-ingredient drugs from SrLC (fixed selection rule in
   `scripts/select_srlc_drugs.py`); 325 safety changes approved 2017–2023 in Boxed Warning,
   Warnings and Precautions or Adverse Reactions.
2. **Mapping.** An LLM maps the text FDA added to MedDRA PTs. Each PT needs a snippet found verbatim
   in the added text and at least one FAERS report; a seeded random sample of 40 was reviewed by hand.
   Result: 603 drug–event pairs.
3. **Novelty.** For each pair, the label version in force just before the change (DailyMed) is
   checked for the event, first lexically, then with the label judge. Only genuinely new risks
   form the primary set (96 new; 92 after removing non-clinical terms such as "Death").
4. **No lookahead.** Statistics use only reports received strictly before the cutoff, applied to
   all four counts. Two cutoffs: the change date, and six months earlier (against stimulated
   reporting).
5. **Lead time.** Stepping back quarterly to 2004, the first cutoff at which a method fired.
6. **Controls.** Each drug's frequently reported events that never reached its label, confirmed
   not labeled by the judge; their flag rate approximates a false-positive rate.
7. **Methods compared.** Evans (PRR ≥ 2, χ² ≥ 4, a ≥ 3), ROR (lower 95% CI > 1, a ≥ 3), IC025 > 0.
8. **Uncertainty.** 95% CIs from a bootstrap that resamples drugs, not pairs.

### B. Label-check evaluation

- 80 drug–event pairs hand-labeled against the current label (half FDA-added events, half frequent
  events), labeled blind to which was which.
- **Retrieval:** recall@k of the section that holds the evidence.
- **Judge:** accuracy, precision and recall against an exact-term baseline; citation rejection rate.

## 5. Decisions made during the build

Each of these was decided before the results it affects were computed, and is recorded in the code
or data card that implements it.

| Decision | Why |
|---|---|
| **Evans as the default signal rule** | On heavily reported drugs, significance-only rules flag tiny effects (metformin + headache: PRR 1.32, flagged by ROR and IC). Evans has an effect-size floor. Chosen before any backtest result. |
| **Added a novelty check** | A hand review of 40 mapped label changes found 22 events already on the label (rewordings, new populations, risks of a co-administered drug). Keeping them would make the backtest test detection of known risks. |
| **Novelty validated against the hand review** | The lexical check missed 8 of 20 rewordings, so innovator "new" pairs were re-checked by the judge on the prior label. Final check: 0 of 22 known-not-new events called new. |
| **Bootstrap resamples drugs** | A few drugs contribute many pairs (lenalidomide 66, denosumab 47); resampling pairs would understate uncertainty. |
| **Manual SrLC page capture** | The SrLC site blocks automated requests and its export has no change text or dates per change, so the 60 detail pages were saved from a browser and parsed (underlined text = added text). |
| **Chroma's built-in MiniLM** instead of sentence-transformers | Same model family without a PyTorch install; ranking uses exact cosine similarity. |
| **Extra verdicts** | "No signal detected" and "Signal, label status unknown" cover cases that would otherwise be forced into a misleading bucket. |
| **Contraindications never count as labeling** | "Contraindicated in patients with diabetic ketoacidosis" describes a pre-existing condition, not a drug effect. |
| **Judge evaluation loads the exact labeled version** | Labels change; evaluating on a different version than the one hand-labeled would mix up judge errors with label drift. |
| **Non-clinical terms excluded** (Death, Overdose, Off label use …) | Same filter for positives and controls; these are outcomes or circumstances, not adverse reactions. |

## 6. Worked example: confounding by indication

Diabetic ketoacidosis (DKA) is a complication of diabetes, so any diabetes drug will show some DKA
disproportion. Comparing two diabetes drugs on reports received before 2014-06-01:

| Drug | DKA reports | Expected by chance | PRR (95% CI) |
|---|---|---|---|
| Metformin | 17 | 7.3 | 2.34 (1.45–3.76) |
| Canagliflozin | 21 | 0.55 | 38.1 (25.0–58.0) |

Metformin's modest signal is what the disease alone produces; canagliflozin's is about 16 times
larger, with non-overlapping intervals. FDA added DKA to SGLT2-inhibitor labels in 2015. The system
compares against all drugs, which is the standard first-pass screen; an active-comparator analysis
(comparing within a therapeutic class) is future work. Reproduce with:

```bash
python -m src.signal "METFORMIN HYDROCHLORIDE" "Diabetic ketoacidosis" --as-of 2014-06-01
python -m src.signal "CANAGLIFLOZIN" "Diabetic ketoacidosis" --as-of 2014-06-01
```

## 7. Known limitations

- **FAERS is spontaneous reporting:** under-reporting, duplicates, missing data, and associations,
  not causation.
- **Confounding by indication, stimulated reporting and masking.** The cutoff design limits
  stimulated reporting in the backtest, not in live use.
- **PT-level analysis splits related terms** ("hepatic failure" vs "drug-induced liver injury").
- **Count queries can't de-duplicate reports.** Reports are dated by first receipt but carry their
  latest version's content, a small residual lookahead.
- **Reports without openFDA name harmonization are excluded** (about 11% of reports).
- **Evaluation scope:** 60 heavily reported drugs; mappings and labels reviewed by a non-clinician
  with LLM assistance; one current label per drug.

Research/portfolio tool. FAERS reports reflect associations, not causation. Not medical advice and
not a validated pharmacovigilance system.
