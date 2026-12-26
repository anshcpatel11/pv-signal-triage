"""LLM "is this event on the label?" judge with a programmatic citation verifier.

Contract
--------
The LLM returns strict JSON::

    {"verdict": "labeled" | "related_term_labeled" | "not_labeled",
     "quotes": [{"passage_id": "P3", "section": "...", "text": "..."}],
     "rationale": "..."}

Citation verifier
-----------------
Every quote must appear verbatim (after collapsing whitespace) inside one of the retrieved
chunks shown to the model. Quotes shorter than MIN_QUOTE_CHARS or containing an ellipsis
(stitched text) are rejected. A "labeled" or "related_term_labeled" verdict must carry at
least one verified quote. The section reported for a quote is taken from the chunk it was
found in (source of truth), not from the model.

On any failure (unparseable JSON, schema violation, unverifiable quote) the judge retries
once with feedback. If the retry also fails, it returns ``not_labeled`` with
``unverified=True``. Every rejection is logged and appended to
data/cache/judge_rejections.jsonl.
"""
from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass, field, asdict
from datetime import datetime, timezone
from pathlib import Path

from .config import CACHE_DIR
from .labels import Chunk, SECTION_TITLES
from .llm import LLMClient

log = logging.getLogger(__name__)

VERDICTS = ("labeled", "related_term_labeled", "not_labeled")
MIN_QUOTE_CHARS = 12
MAX_QUOTES = 4
REJECTION_LOG = CACHE_DIR / "judge_rejections.jsonl"

_WS = re.compile(r"\s+")


def norm(text: str) -> str:
    return _WS.sub(" ", text).strip()


class JudgeParseError(ValueError):
    pass


# ---- parsing -------------------------------------------------------------------------------
def parse_judge_json(text: str | None) -> dict:
    """Parse and validate the judge's JSON. Tolerates code fences and surrounding prose.

    Raises JudgeParseError with a human-readable reason on anything malformed.
    """
    if text is None or not str(text).strip():
        raise JudgeParseError("empty response")
    s = str(text).strip()
    fence = re.search(r"```(?:json)?\s*(.*?)```", s, re.DOTALL)
    if fence:
        s = fence.group(1).strip()
    if not s.startswith("{"):
        start, end = s.find("{"), s.rfind("}")
        if start == -1 or end <= start:
            raise JudgeParseError("no JSON object found")
        s = s[start:end + 1]
    try:
        data = json.loads(s)
    except json.JSONDecodeError as exc:
        raise JudgeParseError(f"invalid JSON: {exc.msg}") from None
    if not isinstance(data, dict):
        raise JudgeParseError("top-level JSON is not an object")

    verdict = data.get("verdict")
    if verdict not in VERDICTS:
        raise JudgeParseError(f"invalid verdict {verdict!r}")
    quotes = data.get("quotes", [])
    if quotes is None:
        quotes = []
    if not isinstance(quotes, list):
        raise JudgeParseError("quotes is not a list")
    clean = []
    for q in quotes:
        if not isinstance(q, dict) or not isinstance(q.get("text"), str):
            raise JudgeParseError("each quote must be an object with a string 'text'")
        clean.append({"text": q["text"], "section": str(q.get("section", "")),
                      "passage_id": str(q.get("passage_id", ""))})
    rationale = data.get("rationale", "")
    return {"verdict": verdict, "quotes": clean, "rationale": rationale if isinstance(rationale, str) else ""}


# ---- verification --------------------------------------------------------------------------
@dataclass
class VerifiedQuote:
    text: str
    section: str
    chunk_id: str
    effective_time: str


@dataclass
class QuoteCheck:
    verified: list[VerifiedQuote]
    rejected: list[dict]  # {"text", "reason"}

    @property
    def ok(self) -> bool:
        return not self.rejected


def verify_quotes(quotes: list[dict], chunks: list[Chunk]) -> QuoteCheck:
    """Check each quote is a verbatim (whitespace-normalized) substring of a retrieved chunk."""
    normed = [(c, norm(c.text)) for c in chunks]
    verified, rejected = [], []
    for q in quotes:
        t = norm(q.get("text", ""))
        if len(t) < MIN_QUOTE_CHARS:
            rejected.append({"text": q.get("text", ""), "reason": f"quote shorter than {MIN_QUOTE_CHARS} characters"})
            continue
        if "..." in t or "\u2026" in t:
            rejected.append({"text": q.get("text", ""), "reason": "quote contains an ellipsis (stitched text)"})
            continue
        match = next((c for c, ct in normed if t in ct), None)
        if match is None:
            rejected.append({"text": q.get("text", ""), "reason": "not found verbatim in any retrieved passage"})
            continue
        verified.append(VerifiedQuote(text=t, section=match.section, chunk_id=match.chunk_id,
                                      effective_time=match.effective_time))
    return QuoteCheck(verified, rejected)


# ---- judge ---------------------------------------------------------------------------------
JUDGE_SYSTEM = """You are a pharmacovigilance reviewer deciding whether an adverse event is already \
described in a drug's FDA label ("listed" / "labeled").

Verdicts:
- "labeled": the label describes this event (the same medical concept as the MedDRA Preferred \
Term, including exact synonyms and spelling variants) as a risk, adverse reaction, warning or \
boxed warning of this drug.
- "related_term_labeled": the label does not describe this exact event, but describes a closely \
related one as a risk of the drug: a broader or narrower term (e.g. "hepatic failure" for \
"Drug-induced liver injury"), or a syndrome of which the event is a defining part.
- "not_labeled": neither of the above.

These do NOT make an event labeled: mentioning it only as a contraindicating pre-existing \
condition (e.g. "contraindicated in patients with diabetic ketoacidosis"), as the indication \
or the disease being treated, as an effect of a different drug, or in a statement that it was \
not observed.

Evidence rules:
- Use only the numbered passages provided. Each quote must be copied EXACTLY, character for \
character, as one contiguous span from a single passage. No paraphrasing, no ellipses, no \
joining of separate sentences. Prefer short quotes (one sentence or less).
- For "labeled" and "related_term_labeled" give 1-3 quotes that show the event is described \
as a risk of the drug. For "not_labeled" give no quotes, or quotes showing why a mention does \
not count.
- Report the passage_id (e.g. "P3") and the section name of each quote.
- Keep the rationale to one or two sentences."""

JUDGE_SCHEMA = {
    "type": "object",
    "properties": {
        "verdict": {"type": "string", "enum": list(VERDICTS)},
        "quotes": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "passage_id": {"type": "string"},
                    "section": {"type": "string"},
                    "text": {"type": "string"},
                },
                "required": ["passage_id", "section", "text"],
                "additionalProperties": False,
            },
        },
        "rationale": {"type": "string"},
    },
    "required": ["verdict", "quotes", "rationale"],
    "additionalProperties": False,
}


def build_judge_prompt(drug: str, event: str, chunks: list[Chunk], feedback: str | None = None) -> str:
    lines = [f"Drug: {drug}", f"Adverse event (MedDRA Preferred Term): {event}", "", "Label passages:"]
    for i, c in enumerate(chunks, 1):
        lines.append(f"[P{i}] ({SECTION_TITLES.get(c.section, c.section)}) {c.text}")
    if feedback:
        lines += ["", "A previous answer to this question was rejected by the automatic citation checker:",
                  feedback,
                  "Answer again. Copy every quote exactly from a single passage above."]
    return "\n".join(lines)


@dataclass
class JudgeResult:
    verdict: str
    quotes: list[VerifiedQuote]
    rationale: str
    unverified: bool = False
    attempts: int = 0
    rejections: list[dict] = field(default_factory=list)

    @property
    def is_labeled(self) -> bool:
        return self.verdict in ("labeled", "related_term_labeled") and not self.unverified

    def to_dict(self) -> dict:
        return asdict(self)


class LabelJudge:
    def __init__(self, llm: LLMClient, rejection_log: Path | str | None = REJECTION_LOG, effort: str = "medium"):
        self.llm = llm
        self.rejection_log = Path(rejection_log) if rejection_log else None
        self.effort = effort

    def judge(self, drug: str, event: str, chunks: list[Chunk]) -> JudgeResult:
        rejections: list[dict] = []
        feedback = None
        for attempt in (1, 2):
            prompt = build_judge_prompt(drug, event, chunks, feedback)
            raw = self.llm.json_call(system=JUDGE_SYSTEM, user=prompt, schema=JUDGE_SCHEMA,
                                     purpose="label_judge", effort=self.effort)
            problems: list[str] = []
            try:
                parsed = parse_judge_json(raw)
            except JudgeParseError as exc:
                problems.append(f"response could not be parsed: {exc}")
                parsed = None
            if parsed is not None:
                check = verify_quotes(parsed["quotes"][:MAX_QUOTES], chunks)
                for r in check.rejected:
                    problems.append(f'quote rejected ({r["reason"]}): "{r["text"][:200]}"')
                if parsed["verdict"] != "not_labeled" and not check.verified:
                    problems.append(f'verdict "{parsed["verdict"]}" has no verified supporting quote')
                if not problems:
                    return JudgeResult(parsed["verdict"], check.verified, parsed["rationale"],
                                       attempts=attempt, rejections=rejections)
            rejection = {"drug": drug, "event": event, "attempt": attempt, "problems": problems,
                         "raw": (raw or "")[:2000]}
            rejections.append(rejection)
            self._log_rejection(rejection)
            feedback = "\n".join(f"- {p}" for p in problems)

        return JudgeResult("not_labeled", [], "Citation verification failed twice; label status unverified.",
                           unverified=True, attempts=2, rejections=rejections)

    def _log_rejection(self, rejection: dict) -> None:
        log.warning("judge output rejected (%s / %s, attempt %d): %s", rejection["drug"], rejection["event"],
                    rejection["attempt"], "; ".join(rejection["problems"]))
        if self.rejection_log is None:
            return
        self.rejection_log.parent.mkdir(parents=True, exist_ok=True)
        with self.rejection_log.open("a") as f:
            f.write(json.dumps({"ts": datetime.now(timezone.utc).isoformat(), **rejection}) + "\n")
