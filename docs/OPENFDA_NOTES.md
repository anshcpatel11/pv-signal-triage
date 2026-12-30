# openFDA + SrLC Notes

Field notes for the openFDA and SrLC sources. Items marked *(verify)* were checked against the live API; results are in the findings log below.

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
- The xlsx export has one row per product and no change text; the dated, section-level changes are on each drug's detail page (saved by hand, since the site blocks automated access).
- It records which label section changed and the approval date. The added safety text must be mapped to MedDRA PTs (`scripts/map_changes_to_pt.py`).

## Findings log
FAERS (data `last_updated` 2026-10-28):

- **Drug name case:** `patient.drug.openfda.generic_name.exact` is **case-sensitive** and harmonized names are UPPERCASE. `"METFORMIN HYDROCHLORIDE"` → 60,614 reports; `"metformin hydrochloride"` → 404 NOT_FOUND. The client upper-cases drug names.
- **Event case:** `patient.reaction.reactionmeddrapt.exact` is **case-insensitive**: `"Lactic acidosis"`, `"LACTIC ACIDOSIS"`, and `"lactic acidosis"` all → 32,424.
- **`.exact` matters:** without it, phrase matching on reactions is tokenized. `reactionmeddrapt:"acidosis"` → 74,158 (matches every PT containing the word), so always use `.exact`.
- **No match:** HTTP 404 with `error.code == "NOT_FOUND"` → treated as count 0. Any other 404 raises.
- **Date ranges are inclusive on both ends:** `receivedate:[19000101 TO 20181231]` minus `[19000101 TO 20181230]` = 3,674 = `[20181231 TO 20181231]`. So `as_of` (exclusive, "received before") is implemented as an upper bound of `as_of − 1 day`.
- **Date coverage:** earliest `receivedate` is 1986-12-24; data runs to early 2026.
- **Harmonization coverage:** 18.66M of 21.05M reports (~89%) have at least one drug with `openfda.generic_name`. For 2004–2018 it's 8.67M of 10.04M (~86%).
- **Background-N decision:** N, event_total, drug_total, and a are all restricted to `_exists_:patient.drug.openfda.generic_name`, so all four cells come from the same population (see `src/faers.py`).
- **Brackets in shell:** curl needs `-g` for `[...]` range queries (curl globbing). This is irrelevant to the Python client.
- **Lookahead caveat to carry into the README:** openFDA documents `receivedate` as the date the *first* version of a report was received, but the record content (reactions, drugs) reflects the *latest* version. A follow-up after the cutoff could add a reaction to a report whose `receivedate` is before the cutoff. This is a small residual leak that count queries can't remove. The 6-month-earlier cutoff in the backtest reduces it.
- **Surprise:** metformin + lactic acidosis has 4,696 reports in total but only 774 received before 2016, so most reports are recent (likely litigation- or stimulated-reporting-driven). This is a good illustration of why point-in-time cutoffs matter.

Label retrieval:

- **Apostrophes in MedDRA terms:** FAERS stores them as `^` (`FOURNIER^S GANGRENE`), and openFDA rejects any search containing `^` (HTTP 400, even escaped or URL-encoded). An exact `.exact` match is therefore impossible for these terms. Before the fix, `"Fournier's gangrene"` silently returned 0 reports. The client now uses a phrase match on the analyzed field for them, `patient.reaction.reactionmeddrapt:"fournier s gangrene"`, which returns exactly the 2,491 reports of the exact term. (Caveat: an analyzed phrase can also match a longer PT containing the phrase.)
- **Count endpoint with `limit` > 100 requires an API key** (`API_KEY_MISSING`). Relevant for control-set building.
- **British vs American spelling:** FAERS PTs use MedDRA's British spelling (`DIARRHOEA`, `DYSPNOEA`), while US labels say "diarrhea" and "dyspnea". A naive exact-string "is it on the label?" baseline misses these, which is useful context for the judge's baseline comparison.

### Labels (`/drug/label.json`)
- `openfda.generic_name.exact` is case-sensitive, like the event endpoint: `"CANAGLIFLOZIN"` matches, `"canagliflozin"` → 404.
- `sort=effective_time:desc` works. `openfda.application_number:NDA*` (wildcard) works for filtering to innovator labels.
- **Many labels per generic name:** metformin HCl has 265 labels (generics and repackagers); only 2 are NDA labels. Repackager labels (e.g. Cardinal Health for INVOKANA) carry the NDA number and can be the most recent by `effective_time`.
- **Section coverage** (100 metformin labels): `boxed_warning` 97, `adverse_reactions` 97, `contraindications` 97, `warnings_and_cautions` 92 (newer PLR format), `warnings` 8, and `precautions` 5 (older format). We read all six.
- Section fields are lists of text blocks containing the section number and title inline (e.g. `"5 WARNINGS AND PRECAUTIONS ... 5.1 Lactic Acidosis ..."`) and sometimes stray highlight fragments (`"( 5.3 )"`).
- **Selection rule (implemented in `src/labels.py`):** prefer NDA/BLA labels; take the most recent `effective_time`, then highest `version`, then `set_id`; fall back to all labels if there's no NDA/BLA. Examples: metformin → Glumetza (NDA021748, 2026-09-02); atorvastatin → Lipitor (NDA020702, 2024-04-15); canagliflozin → INVOKANA (NDA204042, repackager label 2026-11-30); warfarin → an ANDA label (no NDA label on openFDA); adalimumab → a biosimilar BLA (most recent). Known weakness: the "most recent" label may be a repackager or biosimilar copy rather than the reference product's own label.
- **Contraindication trap:** metformin labels mention "diabetic ketoacidosis" only as a contraindication ("contraindicated in patients with ... diabetic ketoacidosis"). That's not a labeled adverse reaction. Retrieval ranks that passage first, so the judge prompt explicitly excludes contraindication-only mentions.
