"""DailyMed parsing and the lexical novelty rule (offline)."""
import io
import zipfile

from scripts.check_novelty import latest_before, phrase, previously_labeled
from src.dailymed import Version, archive_ids_by_version, padded_application, safety_sections_from_zip

PAGE = """<table><tr><td>Sep 29, 2025</td><td>59 (current)</td><td></td></tr>
<tr><td>Jul 16, 2025</td><td>58</td><td><a href="/dailymed/getArchivalFile.cfm?archive_id=912128">download</a></td></tr>
<tr><td>Aug 24, 2016</td><td>25</td><td><a href="/dailymed/getArchivalFile.cfm?archive_id=10443">download</a></td></tr></table>"""

SPL = """<?xml version="1.0"?><document xmlns="urn:hl7-org:v3"><component><structuredBody>
<component><section><code code="34084-4"/><title>6 ADVERSE REACTIONS</title><text>Nausea, <b>hypomagnesaemia</b>.</text></section></component>
<component><section><code code="34070-3"/><title>4 CONTRAINDICATIONS</title><text>Diabetic ketoacidosis.</text></section></component>
</structuredBody></component></document>"""


def test_padded_application():
    assert padded_application("NDA19766") == "NDA019766"
    assert padded_application("BLA103795") == "BLA103795"


def test_archive_ids_by_version_skips_current():
    assert archive_ids_by_version(PAGE) == {58: "912128", 25: "10443"}


def test_safety_sections_exclude_contraindications():
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("label.xml", SPL)
    s = safety_sections_from_zip(buf.getvalue())
    assert set(s) == {"adverse_reactions"}
    assert "hypomagnesaemia" in s["adverse_reactions"]


def test_previously_labeled_pt_snippet_and_spelling():
    text = "Hypomagnesemia, symptomatic and asymptomatic, has been reported (6%)."
    assert previously_labeled("Hypomagnesaemia", "", text) == (True, "pt")
    assert previously_labeled("Low magnesium", "symptomatic and asymptomatic (6%)", text) == (True, "snippet")
    assert previously_labeled("Hypokalaemia", "low k", text) == (False, "")  # short snippet ignored
    assert phrase("Nasopharyngitis (6%)") == " nasopharyngitis "


def test_latest_before_is_strict():
    from datetime import date
    vs = [Version("s", 1, date(2016, 1, 1), "a"), Version("s", 2, date(2018, 5, 1), "b")]
    assert latest_before(vs, date(2018, 5, 1)).version == 1
    assert latest_before(vs, date(2015, 1, 1)) is None
