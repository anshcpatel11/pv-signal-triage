"""Disproportionality statistics, implemented exactly as specified in docs/PV_PRIMER.md.

2x2 table:            Event   Not event
            Drug        a         b
            Not drug    c         d

Zero cells: PRR and ROR (and their CIs) are returned as ``None`` when undefined: PRR needs
a > 0 and c > 0; ROR needs all four cells > 0. No Haldane correction is applied anywhere.
IC needs no correction (the +0.5 shrinkage handles zero counts).
"""
from __future__ import annotations

import math
from dataclasses import dataclass, asdict

from scipy.stats import gamma

Z95 = 1.96


@dataclass(frozen=True)
class RatioEstimate:
    value: float | None
    ci_low: float | None
    ci_high: float | None


@dataclass(frozen=True)
class ICEstimate:
    expected: float
    ic: float
    ic025: float
    ic975: float


@dataclass(frozen=True)
class DisproportionalityResult:
    a: int
    b: int
    c: int
    d: int
    n: int
    prr: RatioEstimate
    ror: RatioEstimate
    chi2_yates: float | None
    ic: ICEstimate
    evans_signal: bool
    ror_signal: bool
    ic_signal: bool

    def to_dict(self) -> dict:
        return asdict(self)


def _check(a: int, b: int, c: int, d: int) -> None:
    for name, v in (("a", a), ("b", b), ("c", c), ("d", d)):
        if v < 0:
            raise ValueError(f"2x2 cell {name} is negative ({v}); counts are inconsistent")


def prr(a: int, b: int, c: int, d: int) -> RatioEstimate:
    """PRR = [a/(a+b)] / [c/(c+d)], SE(ln PRR) = sqrt(1/a - 1/(a+b) + 1/c - 1/(c+d))."""
    _check(a, b, c, d)
    if a == 0 or c == 0:
        return RatioEstimate(None, None, None)
    value = (a / (a + b)) / (c / (c + d))
    se = math.sqrt(1 / a - 1 / (a + b) + 1 / c - 1 / (c + d))
    return RatioEstimate(value, math.exp(math.log(value) - Z95 * se), math.exp(math.log(value) + Z95 * se))


def ror(a: int, b: int, c: int, d: int) -> RatioEstimate:
    """ROR = (a*d)/(b*c), SE(ln ROR) = sqrt(1/a + 1/b + 1/c + 1/d)."""
    _check(a, b, c, d)
    if min(a, b, c, d) == 0:
        return RatioEstimate(None, None, None)
    value = (a * d) / (b * c)
    se = math.sqrt(1 / a + 1 / b + 1 / c + 1 / d)
    return RatioEstimate(value, math.exp(math.log(value) - Z95 * se), math.exp(math.log(value) + Z95 * se))


def chi2_yates(a: int, b: int, c: int, d: int) -> float | None:
    """chi2 = N (|ad - bc| - N/2)^2 / [(a+b)(c+d)(a+c)(b+d)]. None if a margin is zero."""
    _check(a, b, c, d)
    n = a + b + c + d
    denom = (a + b) * (c + d) * (a + c) * (b + d)
    if denom == 0:
        return None
    return n * (abs(a * d - b * c) - n / 2) ** 2 / denom


def information_component(a: int, b: int, c: int, d: int) -> ICEstimate:
    """Shrinkage IC (Noren et al. 2013): IC = log2[(a+0.5)/(E+0.5)], E = (a+b)(a+c)/N.

    Credibility interval from Gamma(shape=a+0.5, rate=E+0.5) quantiles, log2-transformed.
    """
    _check(a, b, c, d)
    n = a + b + c + d
    if n == 0:
        raise ValueError("empty 2x2 table")
    expected = (a + b) * (a + c) / n
    shape, scale = a + 0.5, 1 / (expected + 0.5)
    return ICEstimate(
        expected=expected,
        ic=math.log2((a + 0.5) / (expected + 0.5)),
        ic025=math.log2(gamma.ppf(0.025, a=shape, scale=scale)),
        ic975=math.log2(gamma.ppf(0.975, a=shape, scale=scale)),
    )


def evans_signal(a: int, prr_value: float | None, chi2: float | None) -> bool:
    """Evans et al. criteria: PRR >= 2 and chi2 >= 4 and a >= 3."""
    return prr_value is not None and chi2 is not None and prr_value >= 2 and chi2 >= 4 and a >= 3


def ror_signal(a: int, ror_est: RatioEstimate) -> bool:
    """ROR criterion used in the backtest: lower 95% CI > 1 and a >= 3."""
    return ror_est.ci_low is not None and ror_est.ci_low > 1 and a >= 3


def ic_signal(ic_est: ICEstimate) -> bool:
    """IC025 > 0."""
    return ic_est.ic025 > 0


def compute_all(a: int, b: int, c: int, d: int) -> DisproportionalityResult:
    p = prr(a, b, c, d)
    r = ror(a, b, c, d)
    x2 = chi2_yates(a, b, c, d)
    ic = information_component(a, b, c, d)
    return DisproportionalityResult(
        a=a, b=b, c=c, d=d, n=a + b + c + d,
        prr=p, ror=r, chi2_yates=x2, ic=ic,
        evans_signal=evans_signal(a, p.value, x2),
        ror_signal=ror_signal(a, r),
        ic_signal=ic_signal(ic),
    )
