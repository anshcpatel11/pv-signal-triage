import json

import pytest

from src.labels import Chunk


def make_chunk(text, section="warnings_and_cautions", i=0):
    return Chunk(chunk_id=f"S:1:{section}:{i}", section=section, text=text, set_id="S", version="1",
                 effective_time="20240101", position=i)


@pytest.fixture
def chunks():
    return [
        make_chunk("5.1 Lactic Acidosis There have been postmarketing cases of metformin-associated "
                   "lactic acidosis, including fatal cases.", "warnings_and_cautions", 0),
        make_chunk("4 CONTRAINDICATIONS Metformin is contraindicated in patients with: Acute or chronic "
                   "metabolic acidosis, including diabetic ketoacidosis, with or without coma.", "contraindications", 1),
        make_chunk("The most common adverse reactions (>5.0%) are diarrhea, nausea/vomiting, flatulence, "
                   "asthenia, indigestion, abdominal discomfort, and headache.", "adverse_reactions", 2),
    ]


class FakeLLM:
    """Returns queued responses for json_call; records prompts. Not a real model."""

    def __init__(self, responses):
        self.responses = list(responses)
        self.prompts = []

    def json_call(self, *, system, user, schema, purpose, effort="medium", max_tokens=16000):
        self.prompts.append({"purpose": purpose, "user": user})
        r = self.responses.pop(0)
        if isinstance(r, Exception):
            raise r
        return r if (r is None or isinstance(r, str)) else json.dumps(r)


@pytest.fixture
def fake_llm():
    return FakeLLM
