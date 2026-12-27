"""SrLC -> MedDRA PT mapping checks. The LLM is faked: these test the verification logic only."""

from src.srlc_mapping import MAP_SCHEMA, build_map_prompt, check_events, map_change

CHANGE = {
    "change_id": "C0001", "drug": "ARIPIPRAZOLE", "drug_name": "ABILIFY",
    "section": "adverse_reactions", "section_raw": "6 Adverse Reactions",
    "subsection": "6.2 Postmarketing Experience", "approval_date": "2020-02-05",
    "added_text": ", oculogyric crisis, and drug reaction with eosinophilia and systemic symptoms (DRESS).",
    "full_text": "Nervous System: Grand Mal Convulsion, Choreoathetosis, oculogyric crisis, and drug "
                 "reaction with eosinophilia and systemic symptoms (DRESS).",
}
KNOWN_PTS = {"oculogyric crisis": 812, "drug reaction with eosinophilia and systemic symptoms": 9000}


def pt_reports(pt):
    return KNOWN_PTS.get(pt.lower(), 0)


def test_prompt_separates_added_text_from_context():
    p = build_map_prompt(CHANGE)
    assert "<added_text>" in p and "<context>" in p
    assert p.index("<added_text>") < p.index("<context>")


def test_prompt_omits_context_identical_to_added_text():
    ch = {**CHANGE, "full_text": CHANGE["added_text"]}
    assert "<context>" not in build_map_prompt(ch)


def test_schema_is_strict():
    assert MAP_SCHEMA["additionalProperties"] is False
    assert MAP_SCHEMA["properties"]["events"]["items"]["additionalProperties"] is False


def test_check_events_statuses_and_dedupe():
    events = [
        {"pt": "Oculogyric crisis", "snippet": "oculogyric  CRISIS", "confidence": "high"},
        {"pt": "oculogyric crisis", "snippet": "oculogyric crisis", "confidence": "high"},  # dup PT
        {"pt": "Grand mal convulsion", "snippet": "Grand Mal Convulsion", "confidence": "high"},  # context only
        {"pt": "Made-up term", "snippet": "DRESS", "confidence": "low"},
    ]
    out = check_events(events, CHANGE["added_text"], pt_reports)
    assert [(m.pt, m.status) for m in out] == [
        ("Oculogyric crisis", "ok"),
        ("Grand mal convulsion", "snippet_not_found"),
        ("Made-up term", "pt_not_in_faers"),
    ]
    assert out[0].faers_event_reports == 812


def test_too_short_snippet_rejected():
    out = check_events([{"pt": "Oculogyric crisis", "snippet": "o", "confidence": "high"}],
                       CHANGE["added_text"], pt_reports)
    assert out[0].status == "snippet_not_found"


def test_map_change_retries_once_with_feedback(fake_llm):
    bad = {"events": [{"pt": "DRESS syndrome", "snippet": "(DRESS)", "confidence": "high"}],
           "no_event_reason": ""}
    good = {"events": [
        {"pt": "Drug reaction with eosinophilia and systemic symptoms", "snippet": "drug reaction with eosinophilia",
         "confidence": "high"},
        {"pt": "Oculogyric crisis", "snippet": "oculogyric crisis", "confidence": "high"}],
        "no_event_reason": ""}
    llm = fake_llm([bad, good])
    res = map_change(CHANGE, llm, pt_reports)
    assert res.attempts == 2
    assert [m.status for m in res.mappings] == ["ok", "ok"]
    assert "DRESS syndrome" in llm.prompts[1]["user"] and "no reports in FAERS" in llm.prompts[1]["user"]


def test_map_change_keeps_failures_after_retry(fake_llm):
    bad = {"events": [{"pt": "Oculogyric crisis", "snippet": "eye rolling", "confidence": "high"}],
           "no_event_reason": ""}
    res = map_change(CHANGE, fake_llm([bad, bad]), pt_reports)
    assert res.attempts == 2
    assert [m.status for m in res.mappings] == ["snippet_not_found"]


def test_map_change_no_event(fake_llm):
    res = map_change(CHANGE, fake_llm([{"events": [], "no_event_reason": "dosing text only"}]), pt_reports)
    assert res.mappings == [] and res.no_event_reason == "dosing text only" and res.attempts == 1


def test_map_change_schema_failure_then_success(fake_llm):
    good = {"events": [{"pt": "Oculogyric crisis", "snippet": "oculogyric crisis", "confidence": "high"}],
            "no_event_reason": ""}
    res = map_change(CHANGE, fake_llm([None, good]), pt_reports)
    assert res.schema_failures == 1 and [m.status for m in res.mappings] == ["ok"]
