"""The citation verifier is the guard against hallucinated evidence: test it hard."""
from src.judge import verify_quotes


def q(text):
    return {"text": text, "section": "whatever", "passage_id": "P1"}


def test_exact_quote_accepted_and_section_from_chunk(chunks):
    res = verify_quotes([q("postmarketing cases of metformin-associated lactic acidosis, including fatal cases")], chunks)
    assert res.ok and len(res.verified) == 1
    assert res.verified[0].section == "warnings_and_cautions"  # taken from the chunk, not the model
    assert res.verified[0].chunk_id == chunks[0].chunk_id


def test_whitespace_differences_tolerated(chunks):
    res = verify_quotes([q("metformin-associated\n  lactic   acidosis,\tincluding fatal cases.")], chunks)
    assert res.ok


def test_paraphrase_rejected(chunks):
    res = verify_quotes([q("there were fatal postmarketing cases of lactic acidosis associated with metformin")], chunks)
    assert not res.ok and not res.verified
    assert "not found verbatim" in res.rejected[0]["reason"]


def test_fabricated_quote_rejected(chunks):
    res = verify_quotes([q("Metformin causes severe rhabdomyolysis in elderly patients.")], chunks)
    assert not res.ok


def test_case_change_rejected(chunks):
    res = verify_quotes([q("POSTMARKETING CASES OF METFORMIN-ASSOCIATED LACTIC ACIDOSIS")], chunks)
    assert not res.ok


def test_single_word_change_rejected(chunks):
    res = verify_quotes([q("postmarketing cases of metformin-associated lactic acidosis, including rare cases")], chunks)
    assert not res.ok


def test_ellipsis_stitching_rejected(chunks):
    res = verify_quotes([q("cases of metformin-associated lactic acidosis ... including fatal cases")], chunks)
    assert not res.ok and "ellipsis" in res.rejected[0]["reason"]


def test_too_short_rejected(chunks):
    res = verify_quotes([q("headache")], chunks)
    assert not res.ok and "shorter" in res.rejected[0]["reason"]


def test_quote_spanning_two_chunks_rejected(chunks):
    spanning = "including fatal cases. 4 CONTRAINDICATIONS Metformin is contraindicated"
    res = verify_quotes([q(spanning)], chunks)
    assert not res.ok


def test_quote_outside_retrieved_chunks_rejected(chunks):
    # Present in the first chunk only; verifier given the others -> must reject.
    res = verify_quotes([q("metformin-associated lactic acidosis, including fatal cases")], chunks[1:])
    assert not res.ok


def test_mixed_quotes_partially_verified(chunks):
    res = verify_quotes([q("abdominal discomfort, and headache"), q("invented sentence about the drug")], chunks)
    assert len(res.verified) == 1 and len(res.rejected) == 1 and not res.ok
