# openFDA + SrLC Notes

Verify anything marked **(verify)** empirically on Day 1 and record what you find at the bottom of this file.

## Auth and limits
- Base: `https://api.fda.gov` (HTTPS only)
- Key: pass as the `api_key` query parameter, loaded from `.env` (`OPENFDA_API_KEY`). Never log the full request URL, since it contains the key.
- With a key: 240 requests/min and 120,000/day. Without one: 1,000/day, which the backtest would exhaust quickly.
- 429 = rate limited → exponential backoff.
- The FAERS endpoint lags real time by ~3–4 months. Irrelevant for the historical backtest; mention it for live use.

## Adverse events: `/drug/event.json`
- Getting a count: search with `limit=1` and read `meta.results.total`. No match returns HTTP 404 with a `NOT_FOUND` error; treat that as count 0, not as a failure.
- Drug field (harmonized): `patient.drug.openfda.generic_name.exact:"METFORMIN HYDROCHLORIDE"` (harmonized names are uppercase; verify)
- Event field: `patient.reaction.reactionmeddrapt.exact:"..."` (verify case and whether `.exact` is case-sensitive)
- Always use `.exact` on these fields. Without it, multi-word values match or count word by word.
- Date window: `receivedate:[20040101+TO+20181231]` (YYYYMMDD, inclusive)
- Combine with `+AND+`. URL-encode quotes and spaces consistently.
- Counting values: `count=patient.reaction.reactionmeddrapt.exact` lists top events for a search. Useful for building control sets.
- There's no top-level `openfda` block on drug/event; harmonized fields live under `patient.drug[].openfda`.
- A report lists multiple drugs and reactions, so a "drug AND event" match doesn't mean that drug caused that event. This is inherent to FAERS.

## Labels: `/drug/label.json`
- Search by `openfda.generic_name.exact:"..."` (verify)
- Sections we care about (field names may vary by label format; verify): `boxed_warning`, `warnings_and_cautions` (newer format), `warnings`, `precautions` (older format), `adverse_reactions`, `contraindications`
- Fields come as lists of text blocks. Keep `set_id`, `version`, and `effective_time` for provenance.
- One generic name can have many labels (different manufacturers or products). Decide on a rule (e.g. most recent `effective_time`, or the reference product if identifiable), document it, and apply it consistently.

## SrLC (ground truth for the backtest)
- FDA's Drug Safety-related Labeling Changes database: safety label changes for NDA/BLA drugs from **January 2016** onward, searchable and downloadable from fda.gov.
- The owner downloads the export to `data/raw/`. Inspect its format and columns first and report them before building on it.
- It records which label section changed and the approval date. The added safety text must be mapped to MedDRA PTs (Day 3).

## Findings log (fill in as you verify)
- 
