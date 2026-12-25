# PV Signal Triage — Project Plan

*Working name — rename freely. Drop this file into the repo root so every Claude Code session has the full spec.*

## 1. What this is

A pharmacovigilance (drug safety) signal-triage system. Given a **drug** and an **adverse event**, it answers the question drug safety teams ask every day:

> *Is this a real safety signal, and is it already on the drug's label?*

It does this by combining three things:

1. **Disproportionality statistics** from FDA adverse event reports (FAERS, via the openFDA API): PRR, ROR, and a Bayesian Information Component (IC) with confidence/credibility intervals.
2. **Hybrid retrieval (RAG) over FDA drug labels** (openFDA label API): finds the label passages, if any, that already cover the event.
3. **A citation-verified LLM summary**: a triage verdict with quoted evidence, where every quote is programmatically checked to exist verbatim in the retrieved label text.

The differentiator is the evaluation: a **retrospective, point-in-time backtest against real FDA safety label changes (2016+)**. For adverse events FDA actually added to labels, would this system have flagged them using only reports FDA had received *before* the change?

## 2. Why it stands out

- **Real pharma workflow.** Signal detection and triage is a core function at every target company.
- **Classical statistics + Bayesian methods + retrieval + LLM.** It shows range rather than an LLM-only demo.
- **No-lookahead evaluation.** This is the same discipline as the date-grouped validation in Weather Screener and the patient-level split in Readmission. It's a consistent rigor story across the portfolio.
- **Hallucination-proof citations by construction.** Every quoted label passage is verified by exact substring match.

## 3. Data sources (all public, free)

| Source | Use | Access |
|---|---|---|
| openFDA `drug/event` (FAERS) | Report counts for 2×2 disproportionality tables, with `receivedate` range filters for point-in-time stats | Free API key: 240 req/min, 120k req/day |
| openFDA `drug/label` | Label sections: boxed warning, warnings and precautions, adverse reactions, contraindications | Same key |
| FDA SrLC database | Ground truth: dated safety-related label changes, Jan 2016 onward | Downloadable from fda.gov (verify export format on Day 0) |

**Field notes:**
- Drug matching: use `patient.drug.openfda.generic_name.exact` (harmonized), not the free-text `medicinalproduct`.
- Event matching: MedDRA Preferred Terms via `patient.reaction.reactionmeddrapt.exact`.
- Use `.exact` on count fields, or multi-word terms get split into separate words.
- The FAERS API lags ~3–4 months behind real time. That's irrelevant for the historical backtest, but note it for live use.

## 4. Architecture

```
            ┌─────────────────────┐
drug, event │  FAERS client       │  cached count queries (a, a+b, a+c, N)
──────────▶ │  + 2x2 builder      │  optional as-of date cutoff
            └─────────┬───────────┘
                      ▼
            ┌─────────────────────┐
            │ Disproportionality  │  PRR + CI, ROR + CI, chi², IC (BCPNN) + IC025
            │ + signal criteria   │  e.g. Evans: PRR≥2, χ²≥4, a≥3 ; IC025>0
            └─────────┬───────────┘
                      ▼
            ┌─────────────────────┐
            │ Label retrieval     │  section-aware chunks; hybrid BM25 + dense
            │ (Chroma, local      │  embeddings; LLM query expansion for
            │  embeddings)        │  MedDRA term ↔ label wording synonyms
            └─────────┬───────────┘
                      ▼
            ┌─────────────────────┐
            │ Labeled? judge      │  labeled / related term / not labeled
            │ + citation verifier │  quotes must match retrieved text exactly
            └─────────┬───────────┘
                      ▼
       Triage verdict: Potential new signal | Known (labeled) | Insufficient data
       + stats table + cited evidence + standard FAERS caveats
```

**Stack:** Python, requests + on-disk cache (SQLite or JSON), pandas/numpy/scipy, Chroma, sentence-transformers (local, free), rank-bm25, an LLM API (Anthropic or OpenAI) for query expansion, judging, and summaries, Streamlit UI, and pytest.

## 5. Evaluation design (the centerpiece)

### A. Retrospective backtest
1. From SrLC, select label changes that **added a new adverse reaction or warning** (roughly 2017–2023, so FAERS has pre-change history).
2. Map each added safety text to MedDRA PT(s). Use LLM-assisted mapping, then manually verify a random subset and report mapping accuracy.
3. For each (drug, event, change date), compute disproportionality using **only reports received before the change date**. Also run a stricter cutoff (change date minus 6 months) to avoid **stimulated reporting**: reports spike after a safety communication, which would leak the answer.
4. Step the cutoff back quarterly to find when each pair **first crossed the signal threshold**, giving a lead time.
5. **Controls (negatives):** high-count drug–event pairs that were never added to the label during the window. Report the flag rate on these as an approximate false-positive rate, with the caveat that "not labeled" ≠ "not real."
6. **Compare methods:** PRR vs ROR vs Bayesian IC on sensitivity, lead time, and control flag rate. This turns the backtest into a small methods study.

**Headline metrics:** % of later-labeled events flagged before the change, median lead time (months), control flag rate, all with bootstrap CIs.

### B. RAG / judge evaluation
- Hand-label ~60–100 (drug, event) pairs as labeled / not labeled against current labels.
- **Retrieval:** recall@k for the correct label section.
- **Judge:** accuracy vs a naive baseline (exact term string match on the label text). This shows what retrieval plus synonym handling actually adds.
- **Citations:** exact-match verification rate (target 100% by construction). Count and report any LLM outputs rejected for unverifiable quotes.

## 6. Known limitations (state these explicitly in the README; they're part of the credibility)
- FAERS is spontaneous reporting: under-reporting, duplicates, missing data, and **associations, not causation**.
- Confounding by indication; notoriety/stimulated reporting (handled via the cutoff design); masking effects.
- PT-level analysis splits related terms (e.g. "hepatic failure" vs "drug-induced liver injury"). A stretch goal is grouping clinically related PTs.
- Count-based API queries can't fully deduplicate reports.
- Reports without openFDA name harmonization are excluded.
- Not medical advice and not a validated pharmacovigilance system. This is a portfolio research tool.

## 7. Day-by-day plan

| Day | Goal | Done when |
|---|---|---|
| **0 (setup)** | Accounts, keys, data download, repo | Keys in `.env` (gitignored), SrLC export downloaded and format confirmed, repo created |
| **1** | FAERS client + disproportionality engine | PRR/ROR/IC with CIs; unit tests pass against hand-computed 2×2 tables; as-of-date cutoff works; responses cached |
| **2** | Label ingestion + hybrid retrieval + judge | Section-aware chunks in Chroma; BM25+dense retrieval; judge returns verdict + quotes; citation verifier rejects non-verbatim quotes |
| **3** | Backtest dataset from SrLC | Parsed SrLC → (drug, event PT, change date) set; mapping spot-checked; control set built |
| **4** | Run evaluations | Backtest metrics + method comparison + RAG eval, with plots and bootstrap CIs |
| **5** | App + docs | Streamlit app; README with architecture, results, limitations; tests green |
| **6 (buffer)** | Deploy + polish | Public demo link working; repo clean; numbers final for the resume |

**Scope guard:** if Day 3–4 run long, shrink the backtest sample (e.g. 50–100 label additions) rather than cutting the point-in-time design. The no-lookahead design is the point.

## 8. Target resume bullet (fill in real numbers at the end)
> Built a pharmacovigilance signal-triage system combining FAERS disproportionality analysis (PRR, ROR, Bayesian IC) with hybrid RAG over FDA labels and citation-verified LLM summaries; a point-in-time backtest on N FDA safety label changes flagged X% of later-labeled adverse events a median of Y months before the label change

## 9. Interview prep (learn before applying)
- What PRR, ROR, and IC measure, and why Bayesian shrinkage matters for small counts
- Why disproportionality ≠ causation, and what stimulated reporting is
- Why the cutoff must precede the label change (the leakage analogy)
- How hybrid retrieval handles MedDRA ↔ label-language synonym mismatch
- Why exact-substring citation verification prevents hallucinated evidence
