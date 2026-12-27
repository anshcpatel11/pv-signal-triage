# PV Signal Triage

*Work in progress.* A pharmacovigilance signal-triage system combining FAERS disproportionality analysis with retrieval over FDA drug labels and citation-verified LLM summaries, evaluated with a point-in-time backtest against real FDA safety label changes.

See `PROJECT_PLAN.md` for the full design.

**Disclaimer:** research/portfolio tool. FAERS reports reflect associations, not causation. Not medical advice and not a validated pharmacovigilance system.

## Quick start (Day 1: disproportionality engine)

```bash
pip install -r requirements.txt
python -m src.signal "METFORMIN HYDROCHLORIDE" "Lactic acidosis" --as-of 2016-01-01
pytest -m "not integration"   # offline unit tests
pytest                         # includes live openFDA integration tests
```
An openFDA key in `.env` is optional. Without one the API allows 1,000 requests/day.

## Day 2: label check and triage

```bash
python -m scripts.day2_demo            # 6 well-known pairs end to end; writes results/day2_triage_demo.md
python -m scripts.day2_demo --no-llm   # statistics + retrieval only, no LLM calls
pytest -m llm                          # live LLM test (needs ANTHROPIC_API_KEY in .env)
```

Pipeline: FDA label (selection rule in `src/labels.py`) → section-aware chunks → hybrid retrieval (BM25 + MiniLM embeddings in Chroma, fused with reciprocal rank fusion, LLM query expansion) → LLM judge returning `labeled / related_term_labeled / not_labeled` with quotes → **citation verifier** (every quote must appear verbatim in a retrieved passage, or the answer is rejected) → triage verdict.
