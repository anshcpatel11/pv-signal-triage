"""Judge parsing and retry flow, using a fake LLM (no API calls; responses are test fixtures)."""
import json

import pytest

from src.judge import JudgeParseError, LabelJudge, build_judge_prompt, parse_judge_json
from src.llm import LLMError

GOOD = {"verdict": "labeled",
        "quotes": [{"passage_id": "P1", "section": "Warnings and Precautions",
                    "text": "postmarketing cases of metformin-associated lactic acidosis"}],
        "rationale": "Section 5.1 describes it."}


class TestParse:
    def test_plain(self):
        assert parse_judge_json(json.dumps(GOOD))["verdict"] == "labeled"

    def test_code_fence_and_prose(self):
        text = "Here you go:\n```json\n" + json.dumps(GOOD) + "\n```\nThanks"
        assert parse_judge_json(text)["quotes"][0]["passage_id"] == "P1"

    def test_prose_around_object(self):
        assert parse_judge_json("Answer: " + json.dumps(GOOD) + " end")["verdict"] == "labeled"

    @pytest.mark.parametrize("bad", [None, "", "not json at all", '{"verdict": "labeled", "quotes": [}',
                                     "[1, 2, 3]", '{"quotes": []}', '{"verdict": "maybe", "quotes": []}',
                                     '{"verdict": "labeled", "quotes": "oops"}',
                                     '{"verdict": "labeled", "quotes": [{"section": "x"}]}'])
    def test_malformed_raises(self, bad):
        with pytest.raises(JudgeParseError):
            parse_judge_json(bad)

    def test_missing_quotes_defaults_empty(self):
        assert parse_judge_json('{"verdict": "not_labeled"}')["quotes"] == []


def test_prompt_numbers_passages_and_sections(chunks):
    p = build_judge_prompt("METFORMIN HYDROCHLORIDE", "Lactic acidosis", chunks)
    assert "[P1] (Warnings and Precautions)" in p and "[P2] (Contraindications)" in p


def test_first_attempt_verified(chunks, fake_llm, tmp_path):
    llm = fake_llm([GOOD])
    res = LabelJudge(llm, rejection_log=tmp_path / "r.jsonl").judge("M", "Lactic acidosis", chunks)
    assert res.verdict == "labeled" and not res.unverified and res.attempts == 1 and res.is_labeled
    assert res.quotes[0].section == "warnings_and_cautions"
    assert not (tmp_path / "r.jsonl").exists()


def test_bad_quote_then_retry_succeeds(chunks, fake_llm, tmp_path):
    bad = {**GOOD, "quotes": [{"passage_id": "P1", "section": "W", "text": "metformin frequently causes lactic acidosis"}]}
    llm = fake_llm([bad, GOOD])
    log = tmp_path / "r.jsonl"
    res = LabelJudge(llm, rejection_log=log).judge("M", "Lactic acidosis", chunks)
    assert res.verdict == "labeled" and res.attempts == 2 and not res.unverified
    assert len(res.rejections) == 1
    assert "rejected by the automatic citation checker" in llm.prompts[1]["user"]
    assert len(log.read_text().splitlines()) == 1


def test_two_failures_return_unverified_not_labeled(chunks, fake_llm, tmp_path):
    bad = {**GOOD, "quotes": [{"passage_id": "P1", "section": "W", "text": "a completely made up sentence"}]}
    log = tmp_path / "r.jsonl"
    res = LabelJudge(fake_llm([bad, "garbage {"]), rejection_log=log).judge("M", "X", chunks)
    assert res.verdict == "not_labeled" and res.unverified and not res.is_labeled
    assert res.quotes == [] and res.attempts == 2
    assert len(log.read_text().splitlines()) == 2


def test_labeled_without_quotes_is_rejected(chunks, fake_llm, tmp_path):
    no_quotes = {"verdict": "labeled", "quotes": [], "rationale": "trust me"}
    res = LabelJudge(fake_llm([no_quotes, no_quotes]), rejection_log=tmp_path / "r.jsonl").judge("M", "X", chunks)
    assert res.unverified


def test_not_labeled_without_quotes_is_fine(chunks, fake_llm, tmp_path):
    res = LabelJudge(fake_llm([{"verdict": "not_labeled", "quotes": [], "rationale": "absent"}]),
                     rejection_log=tmp_path / "r.jsonl").judge("M", "Rhabdomyolysis", chunks)
    assert res.verdict == "not_labeled" and not res.unverified


def test_schema_failure_none_triggers_retry(chunks, fake_llm, tmp_path):
    res = LabelJudge(fake_llm([None, GOOD]), rejection_log=tmp_path / "r.jsonl").judge("M", "X", chunks)
    assert res.attempts == 2 and res.verdict == "labeled"


def test_api_error_propagates(chunks, fake_llm, tmp_path):
    with pytest.raises(LLMError):
        LabelJudge(fake_llm([LLMError("boom")]), rejection_log=tmp_path / "r.jsonl").judge("M", "X", chunks)
