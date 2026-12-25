# Day 5 — Streamlit app + README

Paste everything below the line into Claude Code.

---

Today is Day 5. Read CLAUDE.md, PROJECT_PLAN.md and results/RESULTS.md. Work on branch day5-app-docs.

1. app.py (Streamlit): drug + event inputs (autocomplete from cached names if cheap), optional as-of date, stats table, verdict, cited evidence with label section and effective date, persistent caveats banner. Handle API errors gracefully.
2. README.md: problem and why it matters, architecture diagram, how to run locally, evaluation design and results (numbers only from RESULTS.md), limitations (PROJECT_PLAN.md section 6), disclaimer.
3. Confirm all tests pass and that no secrets exist anywhere in git history (git log -p search for key patterns).

End with the standard report and exact steps to deploy on Streamlit Community Cloud (keys in its secrets manager, never the repo).
