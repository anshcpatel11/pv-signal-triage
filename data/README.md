# data/

- `raw/` — downloads you place manually (e.g. the SrLC export). Gitignored.
- `processed/` — small derived datasets the results depend on. Committed, each with a data card.
- `cache/` — API response caches (SQLite). Gitignored, created automatically.

**Cache:** `data/cache/openfda.sqlite` stores every openFDA count response keyed by the exact (unencoded) search expression. The API key is never part of the key or the stored value. Delete the file to force a refetch.
- `cache/llm.sqlite`: every successful LLM response, keyed by a hash of the full request (model, prompts, schema, effort). Reruns are free and reproducible.
- `cache/chroma/`: the persistent Chroma store of label-chunk embeddings.
- `cache/judge_rejections.jsonl`: one line per judge output rejected by the citation verifier or the parser (the judge evaluation reports the rate).
