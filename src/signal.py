"""CLI: python -m src.signal "<drug>" "<event>" [--as-of YYYY-MM-DD] [--json]

Prints the 2x2 table and all disproportionality statistics for a drug / MedDRA PT pair.
"""
from __future__ import annotations

import argparse
import json
import logging
import sys

from .disproportionality import compute_all
from .faers import FAERSClient, OpenFDAError

DISCLAIMER = (
    "Research/portfolio tool. FAERS reports reflect associations, not causation. "
    "Not medical advice and not a validated pharmacovigilance system."
)


def _fmt(x: float | None, nd: int = 4) -> str:
    return "undefined" if x is None else f"{x:.{nd}f}"


def _ci(est) -> str:
    if est.value is None:
        return "undefined"
    return f"{est.value:.4f}  (95% CI {est.ci_low:.4f} - {est.ci_high:.4f})"


def render(counts, res) -> str:
    a, b, c, d = res.a, res.b, res.c, res.d
    w = max(len(f"{x:,}") for x in (a, b, c, d, a + b, c + d, a + c, b + d, res.n)) + 2
    cutoff = f"reports received before {counts.as_of}" if counts.as_of else "all reports to date"
    yes = lambda f: "YES" if f else "no"  # noqa: E731
    lines = [
        f"Drug:   {counts.drug}",
        f"Event:  {counts.event}",
        f"Window: {cutoff} (background = reports with >=1 openFDA-harmonized drug)",
        "",
        f"{'':12}{'Event':>{w}}{'Not event':>{w + 2}}{'Total':>{w}}",
        f"{'Drug':12}{a:>{w},}{b:>{w + 2},}{a + b:>{w},}",
        f"{'Not drug':12}{c:>{w},}{d:>{w + 2},}{c + d:>{w},}",
        f"{'Total':12}{a + c:>{w},}{b + d:>{w + 2},}{res.n:>{w},}",
        "",
        f"PRR          {_ci(res.prr)}",
        f"ROR          {_ci(res.ror)}",
        f"Chi2 (Yates) {_fmt(res.chi2_yates)}",
        f"IC           {res.ic.ic:.4f}  (IC025 {res.ic.ic025:.4f}, IC975 {res.ic.ic975:.4f}; "
        f"expected a = {res.ic.expected:.2f})",
        "",
        f"Signal - Evans (PRR>=2, chi2>=4, a>=3): {yes(res.evans_signal)}",
        f"Signal - ROR (lower CI>1, a>=3):         {yes(res.ror_signal)}",
        f"Signal - IC025 > 0:                      {yes(res.ic_signal)}",
        "",
        DISCLAIMER,
    ]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("drug", help='openFDA harmonized generic name, e.g. "METFORMIN HYDROCHLORIDE"')
    p.add_argument("event", help='MedDRA Preferred Term, e.g. "Lactic acidosis"')
    p.add_argument("--as-of", help="only use reports received before this date (YYYY-MM-DD)")
    p.add_argument("--json", action="store_true", help="print machine-readable JSON")
    args = p.parse_args(argv)
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(name)s: %(message)s")

    try:
        counts = FAERSClient().counts_2x2(args.drug, args.event, args.as_of)
    except (OpenFDAError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    if counts.drug_total == 0:
        print(f"error: no FAERS reports for harmonized generic name {counts.drug!r}", file=sys.stderr)
        return 2
    res = compute_all(*counts.cells())
    if args.json:
        print(json.dumps({"counts": counts.to_dict(), "stats": res.to_dict()}, indent=2))
    else:
        print(render(counts, res))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
