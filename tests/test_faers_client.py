"""Offline tests for the FAERS client: query construction, caching, 404 and 429 handling."""
from datetime import date

import pytest

from src.cache import SQLiteCache
from src.faers import FAERSClient, OpenFDAError, encode_search


class FakeResp:
    def __init__(self, status, body):
        self.status_code, self._body = status, body

    def json(self):
        return self._body


class FakeSession:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []

    def get(self, url, params=None, timeout=None):
        self.calls.append(params)
        return self.responses.pop(0)


def ok(total):
    return FakeResp(200, {"meta": {"results": {"total": total}}})


NOT_FOUND = FakeResp(404, {"error": {"code": "NOT_FOUND", "message": "No matches found!"}})


@pytest.fixture
def make_client(tmp_path, monkeypatch):
    monkeypatch.setattr("src.faers.time.sleep", lambda s: None)

    def _make(responses, api_key="TESTKEY123"):
        return FAERSClient(api_key=api_key, cache=SQLiteCache(tmp_path / "c.sqlite"),
                           session=FakeSession(responses), min_interval=0)
    return _make


def test_same_filters_on_all_four_counts(make_client):
    q = make_client([]).queries_2x2("metformin hydrochloride", "Lactic acidosis", "2016-01-01")
    date_clause = "receivedate:[19000101 TO 20151231]"  # strictly before as_of
    for search in q.values():
        assert date_clause in search
        assert "_exists_:patient.drug.openfda.generic_name" in search
    assert '"METFORMIN HYDROCHLORIDE"' in q["a"] and '"Lactic acidosis"' in q["a"]
    assert "reactionmeddrapt" not in q["drug_total"]
    assert "generic_name.exact" not in q["event_total"]


def test_no_as_of_means_no_date_clause(make_client):
    q = make_client([]).queries_2x2("X", "Y")
    assert all("receivedate" not in s for s in q.values())


def test_counts_and_cells(make_client):
    c = make_client([ok(20), ok(1000), ok(220), ok(100_000)]).counts_2x2("x", "y", date(2018, 1, 1))
    assert c.cells() == (20, 980, 200, 98_800)
    assert c.as_of == "2018-01-01"


def test_404_not_found_is_zero(make_client):
    assert make_client([NOT_FOUND]).count("anything") == 0


def test_other_404_raises(make_client):
    with pytest.raises(OpenFDAError):
        make_client([FakeResp(404, {"error": {"code": "BAD"}})]).count("q")


def test_cache_prevents_refetch_and_excludes_key(make_client, tmp_path):
    client = make_client([ok(7)])
    assert client.count("s") == 7
    assert client.count("s") == 7  # second call served from cache (FakeSession would be empty)
    assert client.n_api_calls == 1 and client.n_cache_hits == 1
    raw = (tmp_path / "c.sqlite").read_bytes()
    assert b"TESTKEY123" not in raw


def test_backoff_on_429_then_success(make_client):
    client = make_client([FakeResp(429, {}), FakeResp(429, {}), ok(5)])
    assert client.count("s") == 5
    assert len(client.session.calls) == 3


def test_gives_up_after_retries_without_leaking_key(make_client):
    client = make_client([FakeResp(429, {})] * 10)
    client.max_retries = 2
    with pytest.raises(OpenFDAError) as e:
        client.count("s")
    assert "TESTKEY123" not in str(e.value)


def test_key_sent_only_when_present(make_client):
    client = make_client([ok(1)], api_key="")
    client.count("s")
    assert "api_key" not in client.session.calls[0]


def test_encoding():
    enc = encode_search('patient.reaction.reactionmeddrapt.exact:"Lactic acidosis" AND receivedate:[19000101 TO 20151231]')
    assert enc == "patient.reaction.reactionmeddrapt.exact:%22Lactic+acidosis%22+AND+receivedate:[19000101+TO+20151231]"


def test_apostrophe_terms_use_analyzed_phrase(make_client):
    q = make_client([]).queries_2x2("CANAGLIFLOZIN", "Fournier's gangrene")
    assert 'patient.reaction.reactionmeddrapt:"fournier s gangrene"' in q["a"]
    assert "'" not in q["event_total"] and "^" not in q["event_total"]


def test_normal_terms_use_exact_field(make_client):
    q = make_client([]).queries_2x2("X", "Lactic acidosis")
    assert 'patient.reaction.reactionmeddrapt.exact:"Lactic acidosis"' in q["a"]


def test_top_terms_parses_caches_and_handles_not_found(make_client):
    body = {"results": [{"term": "NAUSEA", "count": 12}, {"term": "HEADACHE", "count": 5}]}
    c = make_client([FakeResp(200, body), NOT_FOUND])
    assert c.top_terms("x:1", limit=2) == [("NAUSEA", 12), ("HEADACHE", 5)]
    assert c.top_terms("x:1", limit=2) == [("NAUSEA", 12), ("HEADACHE", 5)]  # cached
    assert "count=patient.reaction.reactionmeddrapt.exact" in c.session.calls[0]
    assert "limit=2" in c.session.calls[0]
    assert c.top_terms("y:1", limit=2) == []
    assert len(c.session.calls) == 2
