"""Was each backtest event already on the drug's label before the SrLC change? (DailyMed check)

Rules, fixed before this script was first run on the pairs:
  1. Prior label = the latest DailyMed version PUBLISHED BEFORE the change's FDA approval date.
     Source, in order of preference:
       a. "innovator": the SPL (setid) for the drug's own application with the most versions.
       b. "generic": if (a) has no version before the change date, the same-ingredient SPLs
          (up to the 10 with the most versions) - the latest version before the change date
          across them. Generic labels copy the innovator label but can lag it, so "absent" here
          is weaker evidence than "absent" in (a).
       c. none found -> novelty "unknown".
  2. Previously labeled (novelty "not_new") if, in the prior label's safety sections (boxed
     warning, warnings and precautions, warnings, precautions, adverse reactions; not
     contraindications), after lower-casing, British->American spelling and punctuation removal:
       - the PT appears as a phrase, or
       - the mapping snippet appears as a phrase (numbers dropped; at least 6 characters).
     Otherwise "new".
  3. A lexical check misses rewordings (e.g. a synonym), so "new" can be wrong in that
     direction; it is validated against the author's 40-row review.

Output: data/processed/pair_novelty.csv (one row per backtest pair).
Usage: python -m scripts.check_novelty
"""
from __future__ import annotations

import csv
import re
import sys
from collections import Counter
from datetime import date

from src.config import PROJECT_ROOT
from src.controls import normalize_spelling
from src.dailymed import DailyMedClient, Version

PROCESSED = PROJECT_ROOT / "data" / "processed"
MAX_GENERIC_SETIDS = 10
MIN_SNIPPET_CHARS = 6


def phrase(text: str) -> str:
    """Normalized phrase for matching: spelling-normalized, numbers dropped."""
    t = normalize_spelling(text)
    return " " + " ".join(w for w in t.split() if not re.fullmatch(r"\d+", w)) + " "


def previously_labeled(pt: str, snippet: str, prior_text: str) -> tuple[bool, str]:
    hay = phrase(prior_text)
    if phrase(pt) in hay:
        return True, "pt"
    s = phrase(snippet)
    if len(s.strip()) >= MIN_SNIPPET_CHARS and s in hay:
        return True, "snippet"
    return False, ""


def latest_before(versions: list[Version], cutoff: date) -> Version | None:
    before = [v for v in versions if v.published < cutoff]
    return before[-1] if before else None


def main() -> int:
    dm = DailyMedClient()
    sample = {r["active_ingredient"]: r for r in csv.DictReader(open(PROCESSED / "srlc_drug_sample.csv"))}
    pairs = list(csv.DictReader(open(PROCESSED / "backtest_pairs.csv")))
    innov_cache: dict[str, list[Version]] = {}
    generic_cache: dict[str, list[list[Version]]] = {}

    def innovator_versions(drug: str) -> list[Version]:
        if drug not in innov_cache:
            spls = dm.setids_for_application(sample[drug]["application"])
            innov_cache[drug] = dm.versions(max(spls, key=lambda x: x["spl_version"])["setid"]) if spls else []
        return innov_cache[drug]

    def generic_versions(drug: str) -> list[list[Version]]:
        if drug not in generic_cache:
            spls = sorted(dm.setids_for_name(drug.lower()), key=lambda x: -x["spl_version"])[:MAX_GENERIC_SETIDS]
            generic_cache[drug] = [dm.versions(s["setid"]) for s in spls]
        return generic_cache[drug]

    out, counts = [], Counter()
    for i, p in enumerate(pairs, 1):
        cutoff = date.fromisoformat(p["change_date"])
        prior, source = latest_before(innovator_versions(p["drug"]), cutoff), "innovator"
        if prior is None:
            cands = [v for vs in generic_versions(p["drug"]) if (v := latest_before(vs, cutoff))]
            prior, source = (max(cands, key=lambda v: v.published), "generic") if cands else (None, "none")
        row = {"pair_id": p["pair_id"], "drug": p["drug"], "pt": p["pt"], "change_date": p["change_date"],
               "prior_source": source}
        if prior is None:
            row["novelty"] = "unknown"
        else:
            text = " ".join(dm.safety_text(prior).values())
            hit, how = previously_labeled(p["pt"], p["snippet"], text)
            row.update({"novelty": "not_new" if hit else "new", "matched_on": how,
                        "prior_setid": prior.setid, "prior_version": prior.version,
                        "prior_published": prior.published.isoformat(),
                        "prior_safety_chars": len(text)})
            if not text:
                row["novelty"] = "unknown"
                row["matched_on"] = "no_safety_sections"
        counts[(row["prior_source"], row["novelty"])] += 1
        out.append(row)
        if i % 50 == 0:
            print(f"{i}/{len(pairs)} ({dm.n_requests} requests)", file=sys.stderr)

    fields = ["pair_id", "drug", "pt", "change_date", "novelty", "matched_on", "prior_source",
              "prior_setid", "prior_version", "prior_published", "prior_safety_chars"]
    with open(PROCESSED / "pair_novelty.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(out)
    print("by (source, novelty):", dict(sorted(counts.items())))
    print("novelty:", dict(Counter(r["novelty"] for r in out)), f"; DailyMed requests {dm.n_requests}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
