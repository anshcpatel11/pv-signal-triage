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
- Mappings, pairs, controls: *pending (filled in from script output)*.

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
- **Controls use the current label,** chosen by the Day 2 rule (newest innovator label). For
  ingredients with several products (e.g. oral vs. long-acting injectable), it may not be the
  same product as the SrLC page.
- **FAERS follow-up leak.** Reports are dated by first receipt but carry their latest version's
  reactions, so a small amount of later information can't be excluded (see `docs/OPENFDA_NOTES.md`).

Research/portfolio tool. FAERS reports reflect associations, not causation. Not medical advice
and not a validated pharmacovigilance system.
