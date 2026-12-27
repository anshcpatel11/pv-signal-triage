"""Deterministic control-candidate filters."""
import pytest

from src.controls import is_administrative, lexically_labeled, normalize_spelling


@pytest.mark.parametrize("pt", ["DRUG INEFFECTIVE", "Off label use", "PRODUCT USE IN UNAPPROVED INDICATION",
                                "MATERNAL EXPOSURE DURING PREGNANCY", "INCORRECT DOSE ADMINISTERED", "Overdose",
                                "DEATH", "TOXICITY TO VARIOUS AGENTS"])
def test_administrative_terms(pt):
    assert is_administrative(pt)


@pytest.mark.parametrize("pt", ["HEADACHE", "COMPLETED SUICIDE", "DRUG HYPERSENSITIVITY", "RHABDOMYOLYSIS",
                                "DIABETIC KETOACIDOSIS", "GAMBLING DISORDER"])
def test_clinical_terms_kept(pt):
    assert not is_administrative(pt)


def test_spelling_normalized_both_ways():
    assert normalize_spelling("DIARRHOEA") == normalize_spelling("diarrhea")
    assert normalize_spelling("Oedema peripheral") == normalize_spelling("edema peripheral")
    assert normalize_spelling("HAEMORRHAGE") == normalize_spelling("hemorrhage")


def test_lexical_match_whole_phrase_and_sections():
    sections = {"adverse_reactions": "Common: nausea, diarrhea, and peripheral edema.",
                "contraindications": "Diabetic ketoacidosis."}
    assert lexically_labeled("DIARRHOEA", sections)
    assert not lexically_labeled("OEDEMA PERIPHERAL", sections)  # word order differs: left to the judge
    assert not lexically_labeled("DIABETIC KETOACIDOSIS", sections)  # contraindication only
    assert not lexically_labeled("ACIDOSIS", {"adverse_reactions": "ketoacidosis was seen"})  # whole words only
