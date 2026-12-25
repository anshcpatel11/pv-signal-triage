# CLAUDE.md — PV Signal Triage

This file is loaded automatically at the start of every session. Read it fully, then read the files it points to before writing code.

## What we're building
A pharmacovigilance signal-triage system: given a drug and an adverse event, compute FAERS disproportionality statistics, check whether the event is already on the FDA label (hybrid RAG + citation-verified LLM judge), and output a triage verdict. The centerpiece is a **point-in-time backtest** against real FDA safety label changes.

**Full spec:** `PROJECT_PLAN.md` (source of truth for scope and design)
**Domain knowledge + exact formulas + reference test values:** `docs/PV_PRIMER.md`
**API notes:** `docs/OPENFDA_NOTES.md`
**Today's task:** the owner will paste it from `prompts/dayN.md`. Do only that day's scope.

## Ground rules (non-negotiable)

**Secrets**
- Keys live in `.env` (gitignored). Load via python-dotenv. Never print, log, echo, or commit keys, and never put them in code, tests, notebooks, or error messages.
- Before any commit, check that `git diff --cached` contains no keys.

**Honesty about results**
- Never fabricate, estimate, or "fill in" numbers. Every metric in a README or results file must come from code that was actually run, and the script that produced it must be committed.
- If something fails or a result is weak or negative, report it plainly. A null result reported honestly is acceptable; an inflated one is not.
- If you change a method mid-stream (thresholds, sample, cutoffs), say so and explain why. Don't silently tune on the evaluation set.

**No lookahead**
- Any statistic used in the backtest must use only FAERS reports with `receivedate` before the cutoff. Apply the same cutoff to all four 2×2 counts.
- Never use information from or after a label change to predict that change.

**Statistics**
- Implement formulas exactly as in `docs/PV_PRIMER.md`. Unit tests must check against the reference values listed there, not values you compute yourself.

**Engineering**
- Work on a branch per day (`dayN-<short-name>`). Don't merge to main; the owner merges.
- Cache every API response on disk (SQLite) keyed by the exact query. Never refetch what's cached. Respect rate limits with exponential backoff on 429.
- Data caches and raw downloads stay out of git (see `.gitignore`). Small processed datasets the results depend on (CSV under ~5 MB) go in `data/processed/` and are committed, each with a short data card.
- Pin dependency versions in `requirements.txt`. Use the `pv-signal` conda env (Python 3.12).
- Keep tests passing (`pytest`). Add tests for anything statistical or anything that guards correctness (the citation verifier).

**Communication**
- End every session with a short report: what was built, test results, real example outputs, anything that failed, open questions, and the exact git commands for the owner to merge. Give git commands one per line, never chained, and use `git merge --no-ff --no-edit` so no editor opens.
- Ask before: deleting files, rewriting git history, adding paid services, or changing the evaluation design.

## Disclaimer to keep in the app and README
Research/portfolio tool. FAERS reports reflect associations, not causation. Not medical advice and not a validated pharmacovigilance system.
