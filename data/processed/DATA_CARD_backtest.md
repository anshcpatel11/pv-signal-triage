# Data card: SrLC backtest set

Ground truth for the point-in-time backtest: adverse events FDA added to drug labels in safety
labeling changes approved 2017–2023 (positives), plus frequently reported events never added
(controls). Every count below is printed by the script named next to it. Sections still marked
*pending* are filled in from the script's own output after it runs.

## Source
- **FDA Drug Safety-related Labeling Changes (SrLC) database**, accessdata.fda.gov.
  - Drug index: the database's xlsx export (`data/raw/srlc_drug_index.xlsx`, not committed).
    It has one row per product and no change text.
  - Change text: each drug's SrLC detail page, saved by hand from a browser. The site blocks
    automated requests, so they're not scraped. Pages are in `data/raw/srlc_pages/`, not committed.
- **openFDA**: FAERS (`drug/event`) for report counts, and current labels (`drug/label`) for the
  control check.

## Files and selection rules
| File | Script | Rules |
|---|---|---|
| `srlc_drug_sample.csv` | `scripts/select_srlc_drugs.py` | Single-ingredient products with an SrLC entry since 2017. One product per ingredient: the lowest application number, i.e. the original product. Ranked by FAERS reports received before 2017-01-01. Top 60 kept. |
| `srlc_changes.csv` | `scripts/parse_srlc_pages.py` | Supplements approved 2017-01-01 to 2023-12-31. Safety sections only (Boxed Warning, Warnings and Precautions, Warnings, Precautions, Adverse Reactions). Added text = underlined text, or the whole entry if marked "newly added". Same-day duplicate supplements merged. |
| `srlc_pt_mappings.csv`, `srlc_no_event_changes.csv` | `scripts/map_changes_to_pt.py` | LLM maps added text to MedDRA PTs. Each PT needs a snippet found verbatim in the added text, and at least one FAERS report. One retry with feedback. Failures are kept with a status. |
| `backtest_pairs.csv` | `scripts/map_changes_to_pt.py` | Positives: accepted (drug, PT) mappings, keeping the **earliest** change date. |
| `mapping_review.csv` | `scripts/map_changes_to_pt.py` | 40 accepted mappings sampled at random (seed 20170101), for the owner to check by hand. |
| `backtest_controls.csv`, `control_candidates.csv` | `scripts/build_controls.py` | Controls: for each drug with positives, its top 100 FAERS reactions (reports received before 2024-01-01). Drops administrative terms, PTs from any mapping for that drug, and PTs found word for word in the current label's safety sections. The Day 2 label judge must then say `not_labeled` with verified citations. Up to 3 controls per drug, at most 6 judged candidates. |

## Counts
- Drug sample (`select_srlc_drugs.py`): 3,292 index rows; 3,112 with an ingredient; 2,618
  single-ingredient; 2,559 with a supplement in 2017 or later; 1,499 unique ingredients; 1,015
  with FAERS reports before 2017; 60 selected.
- Changes (`parse_srlc_pages.py`): 60 pages saved, all 60 matched to the sample. Entries
  excluded: 237 outside 2017–2023, 406 in non-safety sections (patient labeling, use in specific
  populations, drug interactions, contraindications and so on), 1 with no identifiable added
  text. 8 same-day duplicate supplements merged. **325 changes kept from 56 drugs.**
  - By section: 191 Warnings and Precautions, 121 Adverse Reactions, 13 Boxed Warning.
  - Added text from: underlines 246; "newly added" marker 32; whole entry where FDA described
    the addition in words, not underlines (e.g. "new subsection added") 47.
  - 4 drugs had no in-window safety changes: albuterol, tiotropium, amlodipine, alendronate.
- Mappings (`map_changes_to_pt.py`, run on the owner's Mac): 325 changes. 220 had at least
  one new event; 105 had none (e.g. REMS renaming, device instructions, dosing; reasons in
  `srlc_no_event_changes.csv`). 730 mappings, all passing the snippet and FAERS checks; 16
  needed one retry. LLM cost $2.93.
- **Positive pairs: 603 (drug, PT) pairs from 52 drugs.** By confidence: 434 high, 127 medium,
  42 low. By change year: 2017 192, 2018 82, 2019 61, 2020 30, 2021 121, 2022 50, 2023 67.
  Concentrated in a few drugs: lenalidomide 66, denosumab 47, levothyroxine 33.
- **Controls (`build_controls.py`): 119 from 48 drugs** (29 drugs with 3, 19 with 1–2; 4 with
  none: clonazepam, diazepam, fluoxetine, zolpidem). Of 5,200 candidates: 586 administrative,
  163 already in a mapping, 1,380 matched on the label word for word, 153 judged labeled,
  2,799 not needed. LLM cost $5.06.
- Owner's mapping review (40 rows; `results/mapping_review_summary.md`): mapping accuracy
  82.5% strict and 95.0% lenient. **22 of 40 events judged not new to the label**; the other 18
  are undecided. This motivated the DailyMed prior-label check before the backtest (Day 4).

## Analysis rules fixed before the backtest (Day 4)
Written before any backtest statistic was computed:
- **Primary positive set excludes administrative PTs,** using the same filter as the controls
  (`is_administrative`). That drops 25 pairs (e.g. Death, Overdose, Intentional product misuse,
  Foetal exposure during pregnancy), leaving 578.
- **Sensitivity analyses:** high-confidence pairs only, and all 603 pairs.
- **Confidence intervals use a bootstrap that resamples drugs, not pairs,** because a few
  drugs contribute many pairs.

## Novelty check (Day 4): was the event already on the label before the change?
Prompted by the owner's review, where 22 of 40 sampled events were judged not new.
- `scripts/check_novelty.py` (lexical, here): the prior label is the latest DailyMed version
  published before the change date, from the innovator SPL, or else from same-ingredient
  generic SPLs. The event counts as present if the PT or the mapping snippet appears in the
  prior safety sections. Result: 285 not new, 261 new, 57 unknown (no prior version).
- **Validation against the owner's 40 rows:** all 12 rows the check called not new, where the
  owner had decided, agree. But it called 8 of the owner's 20 decided not-new rows new. All 8
  are rewordings (e.g. acute interstitial vs tubulointerstitial nephritis) or generic-label
  fallbacks of a different product.
- Fix, fixed before any backtest statistic (`scripts/check_novelty_judge.py`, owner's Mac): a
  generic label without the event now gives "unknown". Innovator "new" pairs are re-checked by
  the Day 2 label judge on the prior label version; labeled or related term means not new.
  Output: `pair_novelty_final.csv` (run on the owner's Mac; 381 LLM calls, about $5.20).
  Final novelty: new 96, not new 412, unknown 95 (strict rule, related term counts as new: 181 / 327 / 95).
  Validation against the owner's 40 reviewed rows: of the 22 the owner marked not new, 18 came out not new,
  4 unknown, 0 new.
- Judge-evaluation labels: `judge_eval_labels.csv`, 80 pairs labeled by the owner on the current label (52
  labeled, 6 related term, 22 not labeled), cross-checked with a second LLM from a different vendor; the owner
  made the final calls. The expected source of each row (FDA-added event or frequent event) is in
  `judge_eval_key.csv`, which the owner did not open while labeling.
- Results: `results/RESULTS.md`.

## Known biases and limitations
- **Heavily reported drugs.** The sample favors well-known drugs with long FAERS histories.
  Results may not carry over to new or rarely used drugs.
- **Change date = FDA approval date of the supplement.** FDA may have known about the risk
  earlier (a safety communication, or a review that started before approval). So lead times
  measure time to the label change, not to FDA's first awareness.
- **"Newly added" in the window isn't always new to the label.** A PT added in 2019 may have
  appeared before 2016 under another wording or in another section. The SrLC pages only go
  back to 2016, so this can't be fully checked.
- **Mapping errors.** The LLM's PT choice is checked by verbatim snippets, FAERS existence and
  the owner's 40-row review. It isn't checked against a MedDRA dictionary, which needs a license.
- **Controls are approximate negatives.** "Not on the label" doesn't mean "not caused by the
  drug". Some controls are the disease being treated (confounding by indication), which
  disproportionality is known to flag.
- **Controls lean toward drugs with shorter labels.** Drugs with long, detailed labels (e.g.
  benzodiazepines) had few unlabeled frequent events, so they have few or no controls.
- **Controls use the current label,** chosen by the Day 2 rule (newest innovator label). For
  ingredients with several products (e.g. oral vs. long-acting injectable), it may not be the
  same product as the SrLC page.
- **FAERS follow-up leak.** Reports are dated by first receipt but carry their latest version's
  reactions, so a small amount of later information can't be excluded (see `docs/OPENFDA_NOTES.md`).

Research/portfolio tool. FAERS reports reflect associations, not causation. Not medical advice
and not a validated pharmacovigilance system.

## Salt-form duplicates (checked on Day 6)
METHOTREXATE / METHOTREXATE SODIUM and OMEPRAZOLE / OMEPRAZOLE MAGNESIUM are separate products in SrLC
and FAERS. No label change is counted twice (no shared change ids). Omeprazole and Prilosec OTC each
received their own changes adding the same three events (arthralgia, rash, blister; months apart), so 3 of
the 92 primary pairs have a near-duplicate under the other salt form. The drug-clustered bootstrap treats
them as separate drugs, which slightly understates the confidence intervals. Left as is; noted here.

