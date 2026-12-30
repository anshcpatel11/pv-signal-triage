import pytest

from src.faers import Counts2x2
from src.judge import JudgeResult, VerifiedQuote
from src.triage import INSUFFICIENT, KNOWN, NO_SIGNAL, POTENTIAL, SIGNAL_LABEL_UNKNOWN, Triage, decide


@pytest.mark.parametrize("a,drug_total,known,signal,expected", [
    (50, 1000, True, True, KNOWN),
    (1, 1000, True, False, KNOWN),        # labeled wins even with few cases
    (2, 1000, False, True, INSUFFICIENT),
    (0, 0, False, False, INSUFFICIENT),
    (20, 1000, False, True, POTENTIAL),
    (20, 1000, False, False, NO_SIGNAL),
])
def test_decide(a, drug_total, known, signal, expected):
    assert decide(a, drug_total, known, signal) == expected


def test_unchecked_label_never_called_new():
    assert decide(20, 1000, False, True, label_checked=False) == SIGNAL_LABEL_UNKNOWN
    assert decide(20, 1000, False, False, label_checked=False) == NO_SIGNAL


class FakeFaers:
    def __init__(self, cells_counts):
        self.c = cells_counts

    def counts_2x2(self, drug, event, as_of=None):
        return Counts2x2(drug.upper(), event, as_of, *self.c)


class FakeLabels:
    def __init__(self, label):
        self.label = label

    def get_label(self, drug):
        return self.label


class FakeRetriever:
    def retrieve(self, label, chunks, event, k=8):
        from src.retrieval import RetrievalResult, Retrieved
        return RetrievalResult([event], [Retrieved(c, 1.0) for c in chunks[:k]], False, [])


class FakeJudge:
    def __init__(self, res):
        self.res = res

    def judge(self, drug, event, chunks):
        return self.res


@pytest.fixture
def label():
    from src.labels import select_label
    return select_label("X", [{"set_id": "s", "version": "1", "effective_time": "20240101",
                               "openfda": {"application_number": ["NDA1"], "brand_name": ["Brand"]},
                               "warnings_and_cautions": ["5.1 Rhabdomyolysis has been reported."]}])


def run(label, judge_res, counts=(20, 1000, 220, 100_000)):
    t = Triage(faers=FakeFaers(counts), labels=FakeLabels(label), retriever=FakeRetriever(),
               judge=FakeJudge(judge_res) if judge_res is not None else None, llm=None)
    return t.run("x", "Rhabdomyolysis")


def test_known_with_quote_in_summary(label):
    jr = JudgeResult("labeled", [VerifiedQuote("Rhabdomyolysis has been reported.", "warnings_and_cautions", "c", "20240101")], "r")
    res = run(label, jr)
    assert res.verdict == KNOWN and res.label_status == "labeled"
    assert '"Rhabdomyolysis has been reported."' in res.summary and "Brand" in res.summary


def test_potential_new_signal(label):
    res = run(label, JudgeResult("not_labeled", [], "absent"))
    assert res.verdict == POTENTIAL and res.signal


def test_unverified_judge_is_not_known_and_flagged(label):
    res = run(label, JudgeResult("not_labeled", [], "x", unverified=True))
    assert res.verdict == POTENTIAL and res.label_status == "unverified"
    assert any("Manual label review" in n for n in res.notes)


def test_no_judge_configured(label):
    res = run(label, None)
    assert res.label_status == "skipped" and res.verdict == SIGNAL_LABEL_UNKNOWN


def test_caveats_always_present(label):
    res = run(label, JudgeResult("not_labeled", [], "absent"))
    assert any("not causation" in c for c in res.caveats)


def test_not_labeled_quotes_are_marked_as_not_counting():
    from src.faers import Counts2x2
    from src.judge import JudgeResult, VerifiedQuote
    from src.triage import render_summary
    jr = JudgeResult("not_labeled", [VerifiedQuote("Contraindicated in diabetic ketoacidosis.", "contraindications",
                                                   "c1", "20240101")], "Only a contraindication.")
    counts = Counts2x2(drug="X", event="Y", as_of=None, a=0, drug_total=0, event_total=0, n=0)
    text = render_summary("No signal detected", counts, None, "evans", False, None, "not_labeled", jr)
    assert "do not count as labeling" in text
