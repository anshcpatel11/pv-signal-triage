"""Backtest engine: point-in-time counts from daily series, date grid, metrics."""
from datetime import date
from itertools import pairwise

import pytest

from src.backtest import DailySeries, SeriesFAERS, add_months, months_between, quarterly_grid


def test_series_counts_strictly_before_cutoff():
    s = DailySeries([(20140103, 2), (20140101, 1), (20140601, 5)])
    assert s.before(date(2014, 1, 1)) == 0  # same-day reports are not "before"
    assert s.before(date(2014, 1, 2)) == 1
    assert s.before(date(2014, 6, 1)) == 3
    assert s.before(date(2014, 6, 2)) == 8
    assert s.first_day == date(2014, 1, 1)
    assert DailySeries([]).before(date(2020, 1, 1)) == 0


def test_add_months_clamps_month_end():
    assert add_months(date(2020, 8, 31), -6) == date(2020, 2, 29)
    assert add_months(date(2021, 3, 31), -1) == date(2021, 2, 28)
    assert add_months(date(2019, 1, 15), -3) == date(2018, 10, 15)


def test_quarterly_grid_oldest_first_ends_at_change():
    g = quarterly_grid(date(2005, 1, 10))
    assert g[-1] == date(2005, 1, 10)
    assert g[0] >= date(2004, 1, 1)
    assert all(add_months(a, 3) == b for a, b in pairwise(g))


def test_months_between():
    assert round(months_between(date(2020, 1, 1), date(2021, 1, 1)), 1) == 12.0


def test_summarize_point_estimates():
    from scripts.run_backtest import summarize
    base = {f"{m}_{c}": 0 for m in ("evans", "ror", "ic") for c in ("change", "minus6m")}
    pairs = [{**base, "drug": "A", "evans_change": 1, "evans_lead_months": 12.0},
             {**base, "drug": "B", "evans_lead_months": ""}]
    controls = [{**base, "drug": "A", "evans_change": 1}, {**base, "drug": "B"}]
    out = summarize(pairs, controls)
    assert out["point"]["sens_evans_change"] == 0.5
    assert out["point"]["ctrl_evans_change"] == 0.5
    assert out["point"]["lead_evans"] == 12.0
    lo, hi = out["ci95"]["sens_evans_change"]
    assert 0 <= lo <= 0.5 <= hi <= 1


@pytest.mark.integration
def test_series_counts_match_direct_count_queries():
    from src.faers import FAERSClient
    fc = FAERSClient()
    sf = SeriesFAERS(fc)
    direct = fc.counts_2x2("CANAGLIFLOZIN", "Diabetic ketoacidosis", "2014-06-01")
    via = sf.counts("CANAGLIFLOZIN", "Diabetic ketoacidosis", date(2014, 6, 1))
    assert via.cells() == direct.cells()
