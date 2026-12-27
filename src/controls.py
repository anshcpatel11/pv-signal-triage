"""Control (negative) pairs for the backtest: frequently reported drug-event pairs whose event is
not on the drug's current label, and so was not added to it during the backtest window.

Candidate filtering here is deterministic; the final "not labeled" decision uses the Day 2 label
judge (src/judge.py), whose citations are verified.
"""
from __future__ import annotations

import re

# Reaction terms that describe how a product was used, a process or an unspecific outcome rather
# than an adverse event. Fixed before any control was built.
ADMIN_EXACT = {
    "DRUG INEFFECTIVE", "OFF LABEL USE", "NO ADVERSE EVENT", "DRUG INTERACTION", "CONDITION AGGRAVATED",
    "DEATH", "TOXICITY TO VARIOUS AGENTS", "TREATMENT NONCOMPLIANCE", "ECONOMIC PROBLEM",
    "DISEASE PROGRESSION", "DISEASE RECURRENCE", "GENERAL PHYSICAL HEALTH DETERIORATION",
    "HOSPITALISATION", "THERAPY CESSATION", "THERAPY INTERRUPTED", "THERAPY NON-RESPONDER",
    "THERAPEUTIC PRODUCT EFFECT DECREASED", "THERAPEUTIC PRODUCT EFFECT INCOMPLETE",
    "THERAPEUTIC RESPONSE DECREASED", "THERAPEUTIC RESPONSE UNEXPECTED",
    "LOSS OF PERSONAL INDEPENDENCE IN DAILY ACTIVITIES", "SURGERY", "ILLNESS", "INJURY",
    "DRUG LEVEL INCREASED", "DRUG LEVEL DECREASED", "INAPPROPRIATE SCHEDULE OF PRODUCT ADMINISTRATION",
}
ADMIN_PATTERNS = re.compile(
    r"PRODUCT|MEDICATION ERROR|EXPOSURE|DOSE|UNAPPROVED|INEFFECTIVE|OVERDOSE|INTENTIONAL|"
    r"WRONG |INCORRECT|ACCIDENTAL|ADMINISTRATION|DEVICE|NONCOMPLIANCE|NON-COMPLIANCE|"
    r"LACK OF EFFICACY|OFF LABEL|SOCIAL |LEGAL |TREATMENT FAILURE|PRESCRIBED"
)

# Sections where a mention means the event is a known risk. Contraindications are left out: a
# condition listed there is a pre-existing state, not a risk of the drug (see OPENFDA_NOTES.md).
LEXICAL_SECTIONS = ("boxed_warning", "warnings_and_cautions", "warnings", "precautions", "adverse_reactions")

_SPELLING = [("oe", "e"), ("ae", "e"), ("isation", "ization"), ("yse", "yze")]
_NON_ALNUM = re.compile(r"[^a-z0-9]+")


def is_administrative(pt: str) -> bool:
    p = " ".join(pt.upper().split())
    return p in ADMIN_EXACT or bool(ADMIN_PATTERNS.search(p))


def normalize_spelling(text: str) -> str:
    """Lowercase, British -> American spelling, punctuation to single spaces (both sides of a match)."""
    t = text.lower()
    for a, b in _SPELLING:
        t = t.replace(a, b)
    return " " + _NON_ALNUM.sub(" ", t).strip() + " "


def lexically_labeled(pt: str, sections: dict[str, str]) -> bool:
    """True if the PT's words appear as a phrase in a safety section (not contraindications)."""
    needle = normalize_spelling(pt)
    if len(needle.strip()) < 3:
        return False
    return any(needle in normalize_spelling(sections.get(s, "")) for s in LEXICAL_SECTIONS)
