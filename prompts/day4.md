# Day 4 — Run the evaluations

Before starting: fill in the "correct?" column in data/processed/mapping_review.csv. Paste everything below the line into Claude Code.

---

Today is Day 4. Read CLAUDE.md and PROJECT_PLAN.md section 5. Work on branch day4-evaluation.

1. Report mapping accuracy from the owner's reviewed data/processed/mapping_review.csv.
2. Backtest: for each pair compute statistics as of the change date AND as of change date minus 6 months. Step the cutoff back quarterly to find the first threshold crossing (lead time). Run for Evans (PRR), ROR (lower CI > 1 with a >= 3), and IC025 > 0.
3. Metrics with bootstrap CIs (resample pairs): % flagged before change, median lead time, control flag rate — compared across the three methods and both cutoffs.
4. RAG eval: generate data/processed/judge_eval_template.csv (~80 pairs, mixed) for the owner to label; if already labeled, compute retrieval recall@k, judge accuracy vs a naive exact-string-match baseline, and citation verification rate.
5. results/RESULTS.md + results/plots/. Report weak or negative findings plainly and note limitations.

End with the standard report including the headline numbers.
