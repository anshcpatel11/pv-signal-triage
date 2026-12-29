"""Triage: combine FAERS disproportionality (Day 1) with the label judge into one verdict.

Verdicts
--------
* Known (labeled): the judge found the event (or a closely related term) on the current
  label, backed by at least one verified quote. Takes precedence over the statistics.
* Insufficient data: fewer than 3 reports for the pair (or no FAERS reports for the drug).
* Potential new signal: not labeled, and the chosen signal criterion fires.
* No signal detected: not labeled, and the criterion does not fire.
* Signal, label status unknown: the criterion fires but the label could not be checked (no
  label found, judge skipped or errored). Never reported as "new" without a label check.
(The plan lists three verdicts; the last two cover cases that otherwise have nowhere to go.)
A judge whose citations failed verification twice counts as not labeled (per the Day 2 spec),
with an explicit "manual review" note.

Signal criterion: Evans (PRR >= 2, chi2 >= 4, a >= 3) by default. It includes an effect-size
floor, which matters for heavily reported drugs, where ROR and IC flag even small,
practically unimportant elevations (e.g. metformin + headache, PRR 1.32). This default was
chosen before any backtest results existed; Day 4 compares all three criteria.

The summary is built from a template using only computed numbers and verified quotes. No
LLM writes free text that reaches the user.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from .disproportionality import DisproportionalityResult, compute_all
from .faers import Counts2x2, FAERSClient
from .judge import JudgeResult, LabelJudge
from .labels import Label, LabelClient, chunk_label, SECTION_TITLES
from .llm import LLMClient, LLMError, LLMUnavailable
from .retrieval import HybridRetriever, RetrievalResult

KNOWN = "Known (labeled)"
INSUFFICIENT = "Insufficient data"
POTENTIAL = "Potential new signal"
NO_SIGNAL = "No signal detected"
SIGNAL_LABEL_UNKNOWN = "Signal, label status unknown"
UNKNOWN_STATUSES = ("skipped", "error", "no_label")
METHODS = ("evans", "ror", "ic")
MIN_CASES = 3

CAVEATS = [
    "FAERS is a spontaneous reporting system: reports reflect associations, not causation, and are "
    "affected by under-reporting, duplicates and missing data.",
    "Disproportionality can reflect confounding by indication (the disease being treated) or "
    "stimulated reporting after publicity, not a drug effect.",
    "Report counts come from openFDA count queries and are not de-duplicated; reports without "
    "openFDA drug-name harmonization are excluded.",
    "Label status is checked against the current FDA label, even when an as-of date is set for the statistics.",
    "Research/portfolio tool. Not medical advice and not a validated pharmacovigilance system.",
]


@dataclass
class TriageResult:
    drug: str
    event: str
    as_of: str | None
    verdict: str
    signal_method: str
    signal: bool
    counts: Counts2x2
    stats: DisproportionalityResult | None
    label: Label | None
    label_status: str  # labeled | related_term_labeled | not_labeled | unverified | no_label | skipped | error
    judge: JudgeResult | None
    retrieval: RetrievalResult | None
    summary: str
    notes: list[str] = field(default_factory=list)
    caveats: list[str] = field(default_factory=lambda: list(CAVEATS))


def signal_fires(stats: DisproportionalityResult, method: str) -> bool:
    if method == "evans":
        return stats.evans_signal
    if method == "ror":
        return stats.ror_signal
    if method == "ic":
        return stats.ic_signal
    raise ValueError(f"unknown method {method!r}; choose from {METHODS}")


def decide(a: int, drug_total: int, label_is_known: bool, signal: bool, label_checked: bool = True) -> str:
    """Pure decision rule (unit-tested)."""
    if label_is_known:
        return KNOWN
    if drug_total == 0 or a < MIN_CASES:
        return INSUFFICIENT
    if not signal:
        return NO_SIGNAL
    return POTENTIAL if label_checked else SIGNAL_LABEL_UNKNOWN


class Triage:
    def __init__(self, faers: FAERSClient | None = None, labels: LabelClient | None = None,
                 llm: LLMClient | None = None, retriever: HybridRetriever | None = None,
                 judge: LabelJudge | None = None, method: str = "evans", k: int = 8):
        if method not in METHODS:
            raise ValueError(f"unknown method {method!r}")
        self.faers = faers or FAERSClient()
        self.labels = labels or LabelClient()
        self.llm = llm
        self.retriever = retriever or HybridRetriever(llm=llm)
        self.judge = judge or (LabelJudge(llm) if llm is not None else None)
        self.method = method
        self.k = k

    def run(self, drug: str, event: str, as_of: str | None = None) -> TriageResult:
        notes: list[str] = []
        counts = self.faers.counts_2x2(drug, event, as_of)
        stats = compute_all(*counts.cells()) if counts.n > 0 else None
        signal = bool(stats) and signal_fires(stats, self.method)

        label = self.labels.get_label(drug)
        retrieval = None
        judge_res = None
        if label is None:
            label_status = "no_label"
            notes.append("No FDA label found for this generic name; label status unknown.")
        else:
            chunks = chunk_label(label)
            retrieval = self.retriever.retrieve(label, chunks, event, k=self.k)
            notes.extend(retrieval.notes)
            if not retrieval.hits:
                label_status = "not_labeled"
                notes.append("The selected label has no safety sections to search; treated as not labeled.")
            elif self.judge is None:
                label_status = "skipped"
                notes.append("Label judge skipped (no LLM configured); label status unknown.")
            else:
                try:
                    judge_res = self.judge.judge(counts.drug, event, [h.chunk for h in retrieval.hits])
                    label_status = "unverified" if judge_res.unverified else judge_res.verdict
                    if judge_res.unverified:
                        notes.append("The judge's citations failed verification twice; treated as not labeled. "
                                     "Manual label review recommended.")
                except LLMUnavailable as exc:
                    label_status = "skipped"
                    notes.append(f"Label judge skipped: {exc}")
                except LLMError as exc:
                    label_status = "error"
                    notes.append(f"Label judge failed: {exc}")

        known = judge_res is not None and judge_res.is_labeled
        verdict = decide(counts.a, counts.drug_total, known, signal, label_checked=label_status not in UNKNOWN_STATUSES)
        summary = render_summary(verdict, counts, stats, self.method, signal, label, label_status, judge_res)
        return TriageResult(drug=counts.drug, event=counts.event, as_of=counts.as_of, verdict=verdict,
                            signal_method=self.method, signal=signal, counts=counts, stats=stats, label=label,
                            label_status=label_status, judge=judge_res, retrieval=retrieval,
                            summary=summary, notes=notes)


_METHOD_DESC = {"evans": "Evans (PRR>=2, chi2>=4, a>=3)", "ror": "ROR lower 95% CI > 1 with a>=3", "ic": "IC025 > 0"}
_STATUS_TEXT = {
    "labeled": "the event is described on the label",
    "related_term_labeled": "a closely related term is described on the label",
    "not_labeled": "no label passage describes this event as a risk of the drug",
    "unverified": "label status could not be verified (citation check failed)",
    "no_label": "no FDA label was found",
    "skipped": "label check not run",
    "error": "label check failed",
}


def _ratio(est) -> str:
    return "undefined" if est.value is None else f"{est.value:.2f} (95% CI {est.ci_low:.2f}-{est.ci_high:.2f})"


def render_summary(verdict, counts, stats, method, signal, label, label_status, judge_res) -> str:
    window = f"reports received before {counts.as_of}" if counts.as_of else "all reports to date"
    parts = [f"{verdict}: {counts.drug} / {counts.event}."]
    if stats is None or counts.drug_total == 0:
        parts.append(f"No FAERS reports found for {counts.drug} ({window}).")
    else:
        parts.append(
            f"FAERS ({window}): {counts.a:,} reports with this drug and event vs {stats.ic.expected:.1f} expected; "
            f"PRR {_ratio(stats.prr)}; IC {stats.ic.ic:.2f} (IC025 {stats.ic.ic025:.2f}). "
            f"Signal by {_METHOD_DESC[method]}: {'yes' if signal else 'no'}."
        )
    if label is not None:
        parts.append(f"Label ({label.brand_name or label.drug}, {label.application_number}, effective "
                     f"{label.effective_date}): {_STATUS_TEXT.get(label_status, label_status)}.")
    else:
        parts.append(f"Label: {_STATUS_TEXT['no_label']}.")
    if judge_res is not None and judge_res.quotes and not judge_res.unverified:
        if not judge_res.is_labeled:
            parts.append("  Passages the judge cited that do not count as labeling (e.g. a contraindication, "
                         "or a pre-existing condition):")
        for q in judge_res.quotes:
            parts.append(f'  [{SECTION_TITLES.get(q.section, q.section)}] "{q.text}"')
    return "\n".join(parts)
