# Day 2 — Label retrieval + judge + citation verifier + triage

Paste everything below the line into Claude Code.

---

Today is Day 2. Read CLAUDE.md and PROJECT_PLAN.md (sections 4 and 5B). Day 1's engine is merged. Work on branch day2-retrieval-judge.

1. src/labels.py: fetch labels from openFDA drug/label by generic name; apply and document a single-label selection rule; extract boxed_warning, warnings_and_cautions / warnings / precautions, adverse_reactions, contraindications; section-aware chunks keeping section name, set_id, version, effective_time. Cache responses.
2. src/retrieval.py: Chroma with a local sentence-transformers model + BM25, hybrid with reciprocal rank fusion. LLM query expansion turning a MedDRA PT into likely label phrasings. Cache LLM calls.
3. src/judge.py: LLM returns strict JSON {verdict: labeled | related_term_labeled | not_labeled, quotes: [{text, section}]}. Citation verifier: each quote must appear verbatim (whitespace-normalized) in a retrieved chunk; on failure retry once, then return not_labeled with flag unverified=true. Log every rejection.
4. src/triage.py: combine Day 1 stats + judge into Potential new signal | Known (labeled) | Insufficient data, with a short cited summary and the FAERS caveats.
5. tests/: verifier accepts exact quotes and rejects paraphrases/fabrications; judge parsing handles malformed JSON; end-to-end run on 5 well-known pairs (mix of labeled and plausibly unlabeled).

End with the standard report, including the full triage output for those 5 pairs.
