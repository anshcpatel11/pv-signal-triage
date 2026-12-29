"""Smoke test: the Streamlit app renders and runs a triage without an Anthropic key."""
import pytest

pytest.importorskip("streamlit")
from streamlit.testing.v1 import AppTest  # noqa: E402


@pytest.mark.integration
def test_app_runs_example_without_llm(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "")
    at = AppTest.from_file("../app.py", default_timeout=180)
    at.run()
    assert not at.exception
    assert any("Research/portfolio tool" in w.value for w in at.warning)
    at.sidebar.button[0].click().run()  # first example: canagliflozin + DKA before 2014-06-01
    run = [b for b in at.button if b.label == "Run triage"][0]
    run.click().run()
    assert not at.exception
    assert any("FAERS 2×2 table" in h.value for h in at.subheader)
