# CLAUDE.md: engineering standards for PV Signal Triage

Read by Claude Code at the start of each session, and the standards any contributor follows.
Design: `docs/DESIGN.md`. Formulas and reference values: `docs/PV_PRIMER.md`. API behavior:
`docs/OPENFDA_NOTES.md`.

## Secrets
- Keys live in `.env` (gitignored) or the deployment's secrets store, loaded with python-dotenv.
  Never print, log, or commit them, or put them in code, tests, or error messages.
- Check `git diff --cached` for keys before every commit.

## Honest results
- Every number in the README or `results/` comes from a committed script that was actually run.
  No estimated or hand-filled metrics.
- Report weak and negative results plainly.
- Analysis rules (samples, thresholds, cutoffs) are fixed before the results they affect are
  computed. Any later change is recorded with its reason; never tune on the evaluation set.
- `python -m scripts.check_consistency` must pass: results regenerate identically and the README
  matches them.

## No lookahead
- Backtest statistics use only FAERS reports received strictly before the cutoff, with the same
  cutoff for all four 2×2 counts.
- Nothing from or after a label change is used to predict that change.

## Statistics
- Formulas follow `docs/PV_PRIMER.md` exactly; unit tests check its independent reference values.

## Engineering
- Cache every API and LLM response on disk, keyed by the exact request; back off on HTTP 429.
- Raw downloads and caches stay out of git. Small processed datasets go in `data/processed/` with
  a data card.
- Pin dependencies in `requirements.txt` (Python 3.12).
- Keep the tests green. Anything statistical, or that guards correctness (the citation verifier,
  the no-lookahead cutoff), needs a test.
- Work on feature branches merged by pull request. Ask before deleting files, rewriting history,
  adding paid services, or changing the evaluation design.

## Disclaimer (keep in the app and README)
Research/portfolio tool. FAERS reports reflect associations, not causation. Not medical advice and
not a validated pharmacovigilance system.
