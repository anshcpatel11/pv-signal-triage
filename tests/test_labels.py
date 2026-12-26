from src.labels import chunk_label, chunk_section, normalize_ws, select_label


def rec(set_id, eff, app, version="1", **sections):
    return {"set_id": set_id, "version": version, "effective_time": eff,
            "openfda": {"application_number": [app], "brand_name": ["B"], "manufacturer_name": ["M"]}, **sections}


def test_prefers_innovator_over_newer_generic():
    lab = select_label("x", [rec("g", "20260101", "ANDA1"), rec("n", "20200101", "NDA1")])
    assert lab.set_id == "n"


def test_most_recent_innovator_then_version_then_set_id():
    recs = [rec("b", "20240101", "NDA1", "3"), rec("a", "20240101", "NDA1", "3"),
            rec("c", "20240101", "NDA1", "2"), rec("d", "20230101", "BLA1", "9")]
    assert select_label("x", recs).set_id == "a"


def test_falls_back_to_generic_when_no_innovator():
    assert select_label("x", [rec("g1", "20200101", "ANDA1"), rec("g2", "20250101", "ANDA2")]).set_id == "g2"


def test_no_records():
    assert select_label("x", []) is None


def test_sections_whitespace_normalized_and_joined():
    lab = select_label("x", [rec("s", "20240101", "NDA1", boxed_warning=["WARNING:\n  A", "B  c"])])
    assert lab.sections == {"boxed_warning": "WARNING: A B c"}


def test_chunks_are_verbatim_slices_and_respect_size():
    sents = [f"Sentence number {i} talks about hepatotoxicity and other things." for i in range(60)]
    text = normalize_ws(" ".join(sents))
    pieces = chunk_section(text, max_words=50)
    assert len(pieces) > 1
    for p in pieces:
        assert p in text
        assert len(p.split()) <= 50
    # every sentence is covered by at least one chunk
    assert all(any(s in p for p in pieces) for s in sents)


def test_overlong_sentence_is_split():
    text = " ".join(["word"] * 300)
    pieces = chunk_section(text, max_words=120)
    assert all(len(p.split()) <= 120 for p in pieces) and all(p in text for p in pieces)


def test_chunk_label_metadata():
    lab = select_label("x", [rec("s", "20240101", "NDA1", "7", warnings_and_cautions=["5.1 A thing. Another thing."],
                                 adverse_reactions=["6 ADVERSE REACTIONS Headache."])])
    ch = chunk_label(lab)
    assert [c.section for c in ch] == ["warnings_and_cautions", "adverse_reactions"]
    assert ch[0].set_id == "s" and ch[0].version == "7" and ch[0].effective_time == "20240101"
    assert [c.position for c in ch] == [0, 1]
