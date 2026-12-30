# Pharmacovigilance primer

## Key concepts
- **FAERS:** FDA Adverse Event Reporting System. Spontaneous reports from patients, clinicians, and manufacturers. It contains **associations, not causation**: under-reporting, duplicates, and missing fields are normal.
- **Disproportionality analysis:** asks whether an event is reported *more often with this drug* than with all other drugs. It's the standard first-pass signal detection method used by FDA, EMA, and industry safety teams.
- **MedDRA Preferred Term (PT):** the standardized adverse event vocabulary FAERS uses (e.g. "Lactic acidosis", "Drug-induced liver injury"). Labels are written in prose, so the same concept can appear with different wording on a label.
- **Stimulated (notoriety) reporting:** reports surge after a safety issue is publicized. For a backtest, reports received after (or shortly before) a label change can leak the answer. That's why the backtest tests a cutoff 6 months before the change as well as the change date itself.
- **Confounding by indication:** an event may be linked to the disease the drug treats, not the drug itself.
- **Masking:** a heavily reported drug–event pair inflates the background rate and hides other signals.

## The 2×2 table

|  | Event E | Not E | Total |
|---|---|---|---|
| **Drug D** | a | b | a+b |
| **Not D** | c | d | c+d |
| **Total** | a+c | b+d | N |

From openFDA counts (same `receivedate` cutoff on all four):
- `a` = reports with D **and** E
- `drug_total` = reports with D → `b = drug_total − a`
- `event_total` = reports with E → `c = event_total − a`
- `N` = all reports in the window → `d = N − drug_total − event_total + a`

**Background choice (document it):** decide whether N counts all reports, or only reports where at least one drug has openFDA name harmonization. The second is more internally consistent, since drug matching uses harmonized names. Pick one, justify it in the README, and use it everywhere.

## Formulas (as implemented in `src/disproportionality.py`)

**PRR (proportional reporting ratio)**
- PRR = [a / (a+b)] / [c / (c+d)]
- SE(ln PRR) = √(1/a − 1/(a+b) + 1/c − 1/(c+d))
- 95% CI = exp(ln PRR ± 1.96 · SE)

**ROR (reporting odds ratio)**
- ROR = (a·d) / (b·c)
- SE(ln ROR) = √(1/a + 1/b + 1/c + 1/d)
- 95% CI = exp(ln ROR ± 1.96 · SE)

**Chi-square with Yates correction**
- χ² = N · (|a·d − b·c| − N/2)² / [(a+b)(c+d)(a+c)(b+d)]

**Evans signal criteria:** PRR ≥ 2 **and** χ² ≥ 4 **and** a ≥ 3

**Information Component (IC), shrinkage version (Norén et al., 2013)**
- Expected count E = (a+b)(a+c) / N
- IC = log₂[(a + 0.5) / (E + 0.5)]
- Credibility interval from the Gamma posterior with shape = a + 0.5 and rate = E + 0.5:
  - IC025 = log₂( Gamma.ppf(0.025, shape = a+0.5, scale = 1/(E+0.5)) )
  - IC975 = log₂( Gamma.ppf(0.975, shape = a+0.5, scale = 1/(E+0.5)) )
  - In scipy: `scipy.stats.gamma.ppf(q, a=a+0.5, scale=1/(E+0.5))`
- **IC signal criterion:** IC025 > 0
- The +0.5 shrinkage is what makes IC robust for small counts. It's the main reason to compare it against PRR and ROR.

**Zero cells:** PRR and ROR are undefined or infinite when a cell is 0. The code returns `None` for the estimate and CI when they are undefined (PRR needs a > 0 and c > 0; ROR needs all four cells > 0) and applies no Haldane correction. IC needs no correction.

## Reference test values (checked in `tests/test_disproportionality.py`)

These were computed independently. Tests must match them to 4 decimal places.

**Case 1:** a = 20, b = 980, c = 200, d = 98,800 (N = 100,000, E = 2.2000)

| Statistic | Value |
|---|---|
| PRR | 9.9000, 95% CI (6.2784, 15.6107) |
| ROR | 10.0816, 95% CI (6.3393, 16.0332) |
| χ² (Yates) | 137.7180 |
| IC | 2.9246, IC025 2.2232, IC975 3.4873 |
| Evans signal | Yes |
| IC025 > 0 signal | Yes |

**Case 2 (zero cell):** a = 0, b = 500, c = 300, d = 99,200 (E = 1.5000)

| Statistic | Value |
|---|---|
| PRR / ROR | undefined → `None` |
| IC | −2.0000, IC025 −11.9919 |
| Evans signal | No (a < 3) |
| IC025 > 0 signal | No |

## Reading results sensibly
- A signal is a **hypothesis to investigate**, not a finding of harm.
- Very large PRR/ROR with tiny `a` is usually noise. That's what the a ≥ 3 rule and IC shrinkage guard against.
- Well-known, heavily reported pairs should show strong signals. Use a few of them as sanity checks in integration tests.
