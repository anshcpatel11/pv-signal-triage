"""Map the text added in an SrLC label change to MedDRA Preferred Terms (PTs) with an LLM.

Every PT the model returns must come with a snippet that occurs verbatim (whitespace- and
case-normalized) in the *added* text of that change, so a mapping can always be traced to the
words FDA added. PTs are also checked against FAERS: a PT with no FAERS reports at all is not
a real (or correctly spelled) MedDRA PT for our purposes. Failures get one retry with feedback;
anything still failing is kept in the output with a status, never silently dropped.
"""
from __future__ import annotations

import json
import re
from collections.abc import Callable
from dataclasses import dataclass, field

from .llm import LLMClient

_WS = re.compile(r"\s+")
MIN_SNIPPET_CHARS = 3
MAX_CONTEXT_CHARS = 3000
MAX_ADDED_CHARS = 6000

MAP_SYSTEM = """You are a pharmacovigilance coder. You read text that FDA newly added to a \
drug's label in a safety-related labeling change, and list the adverse events (risks) that the \
added text newly describes for this drug, each coded as a MedDRA Preferred Term (PT).

Rules:
- Only code adverse events the ADDED TEXT describes as a risk, adverse reaction, warning or \
boxed warning of this drug. The surrounding context is for understanding only.
- Do not code: indications, contraindicated pre-existing conditions, monitoring or dosing \
instructions, lab tests by themselves, drug interactions without an adverse event, \
headings, or events the added text only mentions as absent or not observed.
- One PT per distinct event. Prefer the most specific PT the text supports (e.g. "Drug reaction \
with eosinophilia and systemic symptoms", not "Hypersensitivity"). Do not add broader parent \
terms for the same event.
- Use exact MedDRA PT names and MedDRA spelling, which is British for some terms (e.g. \
"Diarrhoea", "Haemorrhage", "Oesophagitis", "Anaemia", "Oedema peripheral").
- For each PT give "snippet": a short span copied character for character from the ADDED TEXT \
(not the context) that names the event. The added text may be fragments separated by " | "; \
copy from within one fragment.
- confidence: "high" if the PT names the event in the text directly, "medium" if it is a \
standard coding of a described event, "low" if the mapping is uncertain.
- If the added text describes no new adverse event (e.g. it only reorganizes text, adds \
dosing advice, or adds a population statement), return an empty "events" list and say why in \
"no_event_reason". Otherwise set "no_event_reason" to an empty string."""

MAP_SCHEMA = {
    "type": "object",
    "properties": {
        "events": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "pt": {"type": "string"},
                    "snippet": {"type": "string"},
                    "confidence": {"type": "string", "enum": ["high", "medium", "low"]},
                },
                "required": ["pt", "snippet", "confidence"],
                "additionalProperties": False,
            },
        },
        "no_event_reason": {"type": "string"},
    },
    "required": ["events", "no_event_reason"],
    "additionalProperties": False,
}


def norm(text: str) -> str:
    return _WS.sub(" ", text).strip().lower()


def build_map_prompt(change: dict) -> str:
    added = change["added_text"][:MAX_ADDED_CHARS]
    context = change.get("full_text", "")[:MAX_CONTEXT_CHARS]
    parts = [
        f"Drug: {change['drug']} ({change.get('drug_name', '')})",
        f"Label section: {change.get('section_raw') or change.get('section')}",
        f"Subsection: {change.get('subsection') or '(none)'}",
        f"FDA approval date of the change: {change.get('approval_date', '')}",
        "",
        "<added_text>", added, "</added_text>",
    ]
    if context and norm(context) != norm(added):
        parts += ["", "<context>", context, "</context>"]
    return "\n".join(parts)


@dataclass
class Mapping:
    pt: str
    snippet: str
    confidence: str
    status: str  # "ok" | "snippet_not_found" | "pt_not_in_faers"
    faers_event_reports: int | None = None


@dataclass
class MapResult:
    mappings: list[Mapping] = field(default_factory=list)
    no_event_reason: str = ""
    attempts: int = 0
    schema_failures: int = 0


def parse_map_json(text: str) -> tuple[list[dict], str]:
    data = json.loads(text)
    events = [e for e in data.get("events", []) if isinstance(e, dict) and str(e.get("pt", "")).strip()]
    return events, str(data.get("no_event_reason", ""))


def check_events(events: list[dict], added_text: str,
                 pt_reports: Callable[[str], int]) -> list[Mapping]:
    """Verify snippets against the added text and PTs against FAERS. Dedupe PTs (case-insensitive)."""
    added = norm(added_text)
    out: list[Mapping] = []
    seen: set[str] = set()
    for e in events:
        pt = " ".join(str(e["pt"]).split())
        if pt.lower() in seen:
            continue
        seen.add(pt.lower())
        snippet = str(e.get("snippet", ""))
        conf = e.get("confidence", "low")
        s = norm(snippet)
        if len(s) < MIN_SNIPPET_CHARS or s not in added:
            out.append(Mapping(pt, snippet, conf, "snippet_not_found"))
            continue
        n = pt_reports(pt)
        out.append(Mapping(pt, snippet, conf, "ok" if n > 0 else "pt_not_in_faers", n))
    return out


def feedback(bad: list[Mapping]) -> str:
    lines = ["Some items in your previous answer failed checks. Return the full corrected answer."]
    for m in bad:
        if m.status == "snippet_not_found":
            lines.append(f'- PT "{m.pt}": snippet "{m.snippet}" does not occur verbatim in the added text.')
        else:
            lines.append(f'- PT "{m.pt}" has no reports in FAERS, so it is probably not an exact '
                         "MedDRA Preferred Term (check the name and British spelling).")
    return "\n".join(lines)


def map_change(change: dict, llm: LLMClient, pt_reports: Callable[[str], int],
               effort: str = "low") -> MapResult:
    """LLM-map one change, with one retry on failed checks. Raises LLMError/LLMUnavailable."""
    result = MapResult()
    user = build_map_prompt(change)
    for attempt in (1, 2):
        result.attempts = attempt
        text = llm.json_call(system=MAP_SYSTEM, user=user, schema=MAP_SCHEMA,
                             purpose="srlc_pt_mapping", effort=effort, max_tokens=8000)
        if text is None:
            result.schema_failures += 1
            continue
        events, reason = parse_map_json(text)
        mappings = check_events(events, change["added_text"], pt_reports)
        result.mappings, result.no_event_reason = mappings, reason
        bad = [m for m in mappings if m.status != "ok"]
        if not bad:
            break
        user = build_map_prompt(change) + "\n\n" + feedback(bad)
    return result
