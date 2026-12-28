"""SrLC page parser, on a synthetic page that mirrors the real saved-page structure."""
from datetime import date

from src.srlc import parse_page, safety_section

PAGE = """
<html><body>
<h3>EXAMPLEDRUG <small>(NDA-012345)</small></h3>
<h5>(<em><strong>EXAMPLINE HYDROCHLORIDE</strong></em>)</h5>
<h3 class="background_text accordion-header ui-accordion-header">03/15/2019 <small>(SUPPL-12)</small></h3>
<div class="ui-accordion-content">
  <p><a href="x.pdf">Approved Drug Label (PDF)</a></p>
  <h4> 5 Warnings and Precautions </h4>
  <strong>5.7 Pancreatitis</strong>
  <div style="background-color:#fff;"><p></p><p><i>(Newly added subsection)</i></p>
    <p>Acute pancreatitis, including fatal cases, has been reported.</p></div>
  <h4> 6 Adverse Reactions </h4>
  <strong>6.2 Postmarketing Experience</strong>
  <div style="background-color:#fff;"><p><i>Additions and/or revisions underlined:</i></p>
    <p>Gastrointestinal: nausea<u>, pancreatitis</u>, vomiting, <u><u>hiccups</u></u>.</p></div>
  <h4> 8 Use in Specific Populations </h4>
  <strong>8.5 Geriatric Use</strong>
  <div style="background-color:#fff;"><p><i>Additions and/or revisions underlined:</i></p><p>No change.</p></div>
</div>
<h3 class="background_text accordion-header">01/10/2016 <small>(SUPPL-10)</small></h3>
<div class="ui-accordion-content">
  <h4> 6 Adverse Reactions </h4>
  <strong></strong>
  <div style="background-color:#fff;"><p>Addition of hiccups.</p></div>
</div>
</body></html>
"""


def test_header():
    p = parse_page(PAGE)
    assert p.drug_name == "EXAMPLEDRUG" and p.application == "NDA012345"
    assert p.active_ingredient == "EXAMPLINE HYDROCHLORIDE"


def test_supplements_and_entries():
    p = parse_page(PAGE)
    assert [s.supplement for s in p.supplements] == ["SUPPL-12", "SUPPL-10"]
    assert p.supplements[0].approval_date == date(2019, 3, 15)
    e = p.supplements[0].entries
    assert [x.section_name for x in e] == ["Warnings and Precautions", "Adverse Reactions", "Use in Specific Populations"]
    assert e[0].subsection == "5.7 Pancreatitis" and e[0].section_number == "5"


def test_newly_added_marker_takes_full_text_without_marker():
    e = parse_page(PAGE).supplements[0].entries[0]
    assert e.added_rule == "newly_added_marker" and e.newly_added
    assert e.added_text == "Acute pancreatitis, including fatal cases, has been reported."


def test_underlined_fragments_and_nested_u():
    e = parse_page(PAGE).supplements[0].entries[1]
    assert e.added_rule == "underlined"
    assert e.added_text == ", pancreatitis | hiccups"


def test_legend_without_underline_is_empty():
    e = parse_page(PAGE).supplements[0].entries[2]
    assert e.added_rule == "legend_but_no_underline" and e.added_text == ""


def test_no_markup_entry_is_full_text():
    e = parse_page(PAGE).supplements[1].entries[0]
    assert e.added_rule == "no_markup_full_text" and e.added_text == "Addition of hiccups."


def test_safety_sections():
    assert safety_section("Warnings and Precautions") == "warnings_and_cautions"
    assert safety_section("Boxed Warning") == "boxed_warning"
    assert safety_section("Adverse Reactions") == "adverse_reactions"
    assert safety_section("Use in Specific Populations") is None
    assert safety_section("Contraindications") is None
    assert safety_section("PCI/PI/MG (Patient Counseling Information)") is None


def test_changes_from_page_window_sections_and_sample():
    from collections import Counter

    from scripts.parse_srlc_pages import changes_from_page

    sample = {"NDA12345": {"active_ingredient": "EXAMPLINE HYDROCHLORIDE", "drug_name": "EXAMPLEDRUG"}}
    counts = Counter()
    rows = changes_from_page(PAGE, sample, counts)
    # 2016 supplement is outside the window; Geriatric Use is not a safety section.
    assert [(r["approval_date"], r["section"]) for r in rows] == [
        ("2019-03-15", "warnings_and_cautions"), ("2019-03-15", "adverse_reactions")]
    assert rows[0]["drug"] == "EXAMPLINE HYDROCHLORIDE"
    assert counts["entries_outside_window"] == 1
    assert counts["entries_non_safety_section"] == 1

    counts = Counter()
    assert changes_from_page(PAGE, {}, counts) == []
    assert counts["pages_not_in_sample"] == 1


def test_changes_from_page_merges_same_day_duplicate_supplements():
    from collections import Counter

    from scripts.parse_srlc_pages import changes_from_page

    dup = PAGE.replace(
        '<h3 class="background_text accordion-header">01/10/2016 <small>(SUPPL-10)</small></h3>',
        PAGE[PAGE.index('<h3 class="background_text accordion-header ui'):PAGE.index('<h3 class="background_text accordion-header">01/10')]
        .replace("SUPPL-12", "SUPPL-13")
        + '<h3 class="background_text accordion-header">01/10/2016 <small>(SUPPL-10)</small></h3>')
    sample = {"NDA12345": {"active_ingredient": "X", "drug_name": "X"}}
    counts = Counter()
    rows = changes_from_page(dup, sample, counts)
    assert len(rows) == 2
    assert {r["supplements"] for r in rows} == {"SUPPL-12;SUPPL-13"}
    assert counts["entries_merged_duplicate"] == 2


def test_app_key_ignores_leading_zeros_and_dash():
    from src.srlc import app_key
    assert app_key("NDA019766") == app_key("NDA19766") == app_key("NDA-019766") == "NDA19766"
    assert app_key("BLA103795") == "BLA103795"
