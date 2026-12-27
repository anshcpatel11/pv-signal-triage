"""End-to-end against the live openFDA API. Run with: pytest -m integration"""
import pytest

from src.disproportionality import compute_all
from src.faers import FAERSClient

pytestmark = pytest.mark.integration


def test_metformin_lactic_acidosis_is_a_strong_signal():
    # Lactic acidosis is a boxed warning on metformin labels: a well-known, heavily reported pair.
    client = FAERSClient()
    counts = client.counts_2x2("METFORMIN HYDROCHLORIDE", "Lactic acidosis", as_of="2016-01-01")
    a, b, c, d = counts.cells()
    assert min(a, b, c, d) > 0
    res = compute_all(a, b, c, d)
    assert res.evans_signal and res.ror_signal and res.ic_signal
    assert res.prr.value > 10


def test_as_of_is_monotone():
    client = FAERSClient()
    early = client.counts_2x2("METFORMIN HYDROCHLORIDE", "Lactic acidosis", as_of="2010-01-01")
    late = client.counts_2x2("METFORMIN HYDROCHLORIDE", "Lactic acidosis", as_of="2016-01-01")
    for f in ("a", "drug_total", "event_total", "n"):
        assert getattr(early, f) <= getattr(late, f)


def test_label_fetch_and_selection_metformin():
    from src.labels import LabelClient, chunk_label
    label = LabelClient().get_label("METFORMIN HYDROCHLORIDE")
    assert label is not None and label.application_number.startswith(("NDA", "BLA"))
    assert "lactic acidosis" in label.sections["boxed_warning"].lower()
    chunks = chunk_label(label)
    assert chunks and all(c.text in label.sections[c.section] for c in chunks)


def test_apostrophe_event_counts_nonzero():
    counts = FAERSClient().counts_2x2("CANAGLIFLOZIN", "Fournier's gangrene")
    assert counts.a > 0 and counts.event_total > counts.a
