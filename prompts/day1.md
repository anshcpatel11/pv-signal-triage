# Day 1 — FAERS client + disproportionality engine

Paste everything below the line into Claude Code.

---

Today is Day 1. Read CLAUDE.md, PROJECT_PLAN.md, docs/PV_PRIMER.md and docs/OPENFDA_NOTES.md first. Work on branch day1-faers-engine.

1. Project setup: confirm .gitignore covers .env and caches; requirements.txt (pinned); src/ package; tests/; load secrets with python-dotenv.
2. src/faers.py: openFDA drug/event client returning the 2x2 counts (a, drug_total, event_total, N) for a drug + MedDRA PT, with an optional as_of date applied identically to all four counts. SQLite cache keyed by exact query; 404 NOT_FOUND = 0; backoff on 429; never log URLs containing the key. Decide and document the background-N choice (see primer).
3. src/disproportionality.py: PRR, ROR (with 95% CIs), Yates chi-square, IC with IC025/IC975, Evans criteria and IC025>0 — exactly per docs/PV_PRIMER.md, zero cells handled as specified.
4. tests/: unit tests matching BOTH reference cases in the primer to 4 decimals; an integration test running one real, well-known labeled drug-event pair end to end.
5. CLI: python -m src.signal "<drug>" "<event>" [--as-of YYYY-MM-DD] printing the 2x2 table and all statistics.
6. Fill in the findings log in docs/OPENFDA_NOTES.md (name/term case, .exact behaviour, anything surprising).

End with the standard report from CLAUDE.md, including real CLI output for one known pair at two different as-of dates.
