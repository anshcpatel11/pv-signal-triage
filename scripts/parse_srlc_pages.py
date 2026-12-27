"""Parse saved FDA SrLC detail pages into one row per safety-section label change.

Input: a folder of SrLC detail pages saved from a browser (see
data/processed/srlc_drug_sample_checklist.md), default data/raw/srlc_pages/. The pages are
saved by hand because accessdata.fda.gov blocks automated requests.

Rules, all fixed before looking at the pages' contents:
  1. Each page is matched to the drug sample (data/processed/srlc_drug_sample.csv) by
     application number. The sample's active_ingredient is the openFDA generic name used for
     FAERS counts. Pages not in the sample are skipped and counted.
  2. Keep supplements whose FDA approval date is in the window [2017-01-01, 2023-12-31].
  3. Keep entries in safety sections only (Boxed Warning, Warnings and Precautions,
     Warnings, Precautions, Adverse Reactions). See src/srlc.py: SAFETY_SECTIONS.
  4. Drop entries with no identifiable added text (a legend saying additions are underlined,
     but nothing underlined).
  5. FDA sometimes approves the same text in several supplements on the same day (e.g. one per
     formulation). Identical (drug, date, section, added text) rows are merged and their
     supplement numbers joined.

Output: data/processed/srlc_changes.csv, and counts for every exclusion printed to stdout.

Usage: python -m scripts.parse_srlc_pages [--pages DIR]
"""
from __future__ import annotations

import argparse
import csv
import sys
from collections import Counter
from datetime import date
from pathlib import Path

from src.config import PROJECT_ROOT
from src.srlc import app_key, parse_page, safety_section

WINDOW_START = date(2017, 1, 1)
WINDOW_END = date(2023, 12, 31)
SAMPLE = PROJECT_ROOT / "data" / "processed" / "srlc_drug_sample.csv"
OUT = PROJECT_ROOT / "data" / "processed" / "srlc_changes.csv"
DEFAULT_PAGES = PROJECT_ROOT / "data" / "raw" / "srlc_pages"

FIELDS = ["change_id", "drug", "drug_name", "application", "approval_date", "supplements",
          "section", "section_raw", "subsection", "newly_added", "added_rule", "added_text", "full_text"]


def load_sample(path: Path = SAMPLE) -> dict[str, dict]:
    with open(path, newline="") as f:
        return {app_key(row["application"]): row for row in csv.DictReader(f)}


def changes_from_page(html: str, sample: dict[str, dict], counts: Counter) -> list[dict]:
    page = parse_page(html)
    info = sample.get(app_key(page.application))
    if info is None:
        counts["pages_not_in_sample"] += 1
        return []
    counts["pages_parsed"] += 1
    rows: dict[tuple, dict] = {}
    for supp in page.supplements:
        if not (WINDOW_START <= supp.approval_date <= WINDOW_END):
            counts["entries_outside_window"] += len(supp.entries)
            continue
        for e in supp.entries:
            section = safety_section(e.section_name)
            if section is None:
                counts["entries_non_safety_section"] += 1
                continue
            if not e.added_text:
                counts["entries_no_added_text"] += 1
                continue
            key = (supp.approval_date, section, e.subsection, e.added_text)
            if key in rows:
                rows[key]["supplements"] += ";" + supp.supplement
                counts["entries_merged_duplicate"] += 1
                continue
            rows[key] = {
                "drug": info["active_ingredient"],
                "drug_name": info["drug_name"],
                "application": page.application,
                "approval_date": supp.approval_date.isoformat(),
                "supplements": supp.supplement,
                "section": section,
                "section_raw": e.section_name,
                "subsection": e.subsection,
                "newly_added": int(e.newly_added),
                "added_rule": e.added_rule,
                "added_text": e.added_text,
                "full_text": e.full_text,
            }
    return list(rows.values())


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--pages", type=Path, default=DEFAULT_PAGES)
    args = ap.parse_args(argv)

    files = sorted(p for p in args.pages.rglob("*") if p.suffix.lower() in {".html", ".htm"})
    if not files:
        print(f"no .html pages found in {args.pages}", file=sys.stderr)
        return 1
    sample = load_sample()
    counts: Counter = Counter()
    seen_apps: set[str] = set()
    out: list[dict] = []
    for path in files:
        html = path.read_text(encoding="utf-8", errors="replace")
        rows = changes_from_page(html, sample, counts)  # non-SrLC files count as not in sample
        app = rows[0]["application"] if rows else None
        if app and app in seen_apps:
            counts["pages_duplicate"] += 1
            continue
        if app:
            seen_apps.add(app)
        out.extend(rows)

    out.sort(key=lambda r: (r["drug"], r["approval_date"], r["section"]))
    for i, r in enumerate(out, 1):
        r["change_id"] = f"C{i:04d}"
    OUT.parent.mkdir(parents=True, exist_ok=True)
    with open(OUT, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        w.writerows(out)

    missing = sorted(set(sample) - {app_key(a) for a in seen_apps})
    print(f"files {len(files)}; " + "; ".join(f"{k} {v}" for k, v in sorted(counts.items())))
    print(f"changes kept {len(out)} from {len({r['drug'] for r in out})} drugs; "
          f"by section {dict(Counter(r['section'] for r in out))}; "
          f"by rule {dict(Counter(r['added_rule'] for r in out))}")
    print(f"sample drugs with no kept changes or no page: {len(missing)}")
    print(f"wrote {OUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
