# Day 3 — Backtest dataset from SrLC

Before starting: make sure the SrLC export is in data/raw/. Paste everything below the line into Claude Code.

---

Today is Day 3. Read CLAUDE.md and PROJECT_PLAN.md section 5A. Work on branch day3-backtest-data.

1. Inspect the SrLC file(s) in data/raw/ and report the format, columns and row count BEFORE building anything else. Stop and ask if it lacks dates, drug names or changed text.
2. Select changes that ADDED an adverse reaction or warning, roughly 2017-2023. Extract (drug generic name, added safety text, change date, label section). Document every selection rule and exclusion count.
3. Map added text to MedDRA PT(s): LLM-assisted with confidence; validate that each PT actually occurs in FAERS for that drug's reports (or flag it). Write data/processed/mapping_review.csv with a random 40 rows and an empty "correct?" column for the owner to fill in.
4. Build the control set: high-count drug-event pairs for the same drugs that were never added to the label during the window.
5. Save the backtest set + controls to data/processed/ with a data card (selection rules, counts, exclusions, known biases).

End with the standard report. Remind the owner to fill in mapping_review.csv before Day 4.
