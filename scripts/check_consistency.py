"""Consistency check: results are reproducible and the README matches them.

    python -m scripts.check_consistency

1. Re-runs the backtest from cached FAERS data and checks results/backtest_metrics.json is unchanged.
2. Regenerates results/RESULTS.md and checks it is byte-identical to the committed file.
3. Checks every number in the README's results sections (Results at a glance, Evaluation) appears in results/RESULTS.md.
Exits non-zero on any mismatch.
"""
from __future__ import annotations

import json
import re
import subprocess
import sys

from src.config import PROJECT_ROOT

RES = PROJECT_ROOT / "results"


def run(mod: str) -> None:
    subprocess.run([sys.executable, "-m", mod], cwd=PROJECT_ROOT, check=True, capture_output=True)


def main() -> int:
    ok = True
    before_metrics = (RES / "backtest_metrics.json").read_text()
    before_results = (RES / "RESULTS.md").read_text()
    run("scripts.run_backtest")
    if json.loads((RES / "backtest_metrics.json").read_text()) != json.loads(before_metrics):
        ok = False
        print("MISMATCH: re-running the backtest changed backtest_metrics.json")
    else:
        print("ok: backtest re-run reproduces backtest_metrics.json")
    run("scripts.make_results")
    if (RES / "RESULTS.md").read_text() != before_results:
        ok = False
        print("MISMATCH: regenerated RESULTS.md differs from the committed file")
    else:
        print("ok: RESULTS.md regenerates identically from committed outputs")

    readme = (PROJECT_ROOT / "README.md").read_text()
    section = "\n".join(readme.split(h, 1)[1].split("\n## ", 1)[0] for h in ("## Results at a glance", "## Evaluation"))
    results = before_results
    nums = sorted(set(re.findall(r"\d+(?:\.\d+)?%?(?:[–-]\d+(?:\.\d+)?%?)?", section)))
    allowed = {"4", "40", "60", "2017", "2023", "10"}  # sample size, years, "about 10 years" (124/117/123 months)
    missing = [n for n in nums if n not in results and n not in allowed]
    if missing:
        ok = False
        print("MISMATCH: README numbers not found in RESULTS.md:", missing)
    else:
        print(f"ok: all {len(nums)} numbers in the README's results sections appear in RESULTS.md "
              f"(or are sample sizes/years: {sorted(allowed & set(nums))})")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
