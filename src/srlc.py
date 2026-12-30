"""Parse FDA SrLC (Drug Safety-related Labeling Changes) drug detail pages saved from a browser.

Page structure (verified on a saved ABILIFY page):
  <h3>ABILIFY <small>(NDA-021436)</small></h3>
  <h5>(<em><strong>ARIPIPRAZOLE</strong></em>)</h5>
  then one accordion block per approved supplement:
  <h3 class="... accordion-header ...">02/23/2017 <small>(SUPPL-42)</small></h3>
  <div class="ui-accordion-content ...">
      <h4> 5 Warnings and Precautions </h4>      <- label section
      <strong>5.9 Falls</strong>                  <- subsection (may be empty)
      <div style="background-color:#fff ...">     <- the changed text
          <p><i>(Newly added subsection)</i></p>  or  <p><i>Additions and/or revisions underlined</i></p>
          ... text, with additions in <u>...</u>
      </div>
      ... (repeats)
  </div>

Per FDA's legend, underlined text was added or revised. FDA notes exceptions where headings
are underlined. Text under a "Newly added section/subsection" marker is new in full. Some
(mostly older) entries carry neither the legend nor underlining and show only the new text;
those count as new in full. Each entry records which rule produced its added text.
"""
from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field
from datetime import date, datetime

from bs4 import BeautifulSoup, NavigableString, Tag

_WS = re.compile(r"\s+")
_NEW_MARK = re.compile(r"\(?\s*newly\s+added\s+(sub)?section\s*\)?", re.I)
_LEGEND = re.compile(r"\(?\s*(\(?[^()]*\)?\s*)?additions?\s+and/or\s+revisions?\s+(are\s+)?underlined[^)]*\)?:?", re.I)


def ws(text: str) -> str:
    return _WS.sub(" ", text or "").strip()


@dataclass
class ChangeEntry:
    section_number: str
    section_name: str
    subsection: str
    newly_added: bool
    added_text: str  # underlined fragments joined with " | ", or the full text (see added_rule)
    full_text: str
    added_rule: str  # "newly_added_marker" | "underlined" | "no_markup_full_text" | "legend_but_no_underline"


@dataclass
class Supplement:
    approval_date: date
    supplement: str
    entries: list[ChangeEntry] = field(default_factory=list)


@dataclass
class SrlcPage:
    drug_name: str
    application: str
    active_ingredient: str
    supplements: list[Supplement]

    def to_dict(self) -> dict:
        return asdict(self)


def _underlined_fragments(body: Tag) -> list[str]:
    frags = []
    for u in body.find_all("u"):
        if u.find_parent("u") is not None:  # nested <u>: its text is already in the outer one
            continue
        t = ws(u.get_text(" "))
        if t and any(ch.isalnum() for ch in t):
            frags.append(t)
    return frags


def _body_text(body: Tag) -> str:
    text = ws(body.get_text(" "))
    text = _NEW_MARK.sub(" ", text)
    text = _LEGEND.sub(" ", text)
    return ws(text)


def _parse_entry(section_h4: Tag | None, sub: Tag | None, body: Tag) -> ChangeEntry:
    sec = ws(section_h4.get_text(" ")) if section_h4 else ""
    m = re.match(r"^(\d+(?:\.\d+)?)?\s*(.*)$", sec)
    number, name = (m.group(1) or "", m.group(2)) if m else ("", sec)
    raw = ws(body.get_text(" "))
    newly = bool(_NEW_MARK.search(raw))
    full = _body_text(body)
    frags = _underlined_fragments(body)
    if newly:
        added, rule = full, "newly_added_marker"
    elif frags:
        added, rule = " | ".join(frags), "underlined"
    elif not _LEGEND.search(raw):
        # Older entries show only the new text, with no legend and no underlining.
        added, rule = full, "no_markup_full_text"
    else:
        # Legend present but nothing underlined: an edit with no added wording (e.g. a word swap).
        added, rule = "", "legend_but_no_underline"
    return ChangeEntry(number, ws(name), ws(sub.get_text(" ")) if sub else "", newly, added, full, rule)


def parse_page(html: str) -> SrlcPage:
    soup = BeautifulSoup(html, "html.parser")
    drug_name, application, ingredient = "", "", ""
    for h3 in soup.find_all("h3"):
        if "accordion-header" in (h3.get("class") or []):
            continue
        small = h3.find("small")
        if small and re.search(r"(NDA|BLA)-?\d+", small.get_text()):
            application = ws(small.get_text()).strip("()").replace("-", "")
            drug_name = ws(h3.get_text(" ").replace(small.get_text(), ""))
            h5 = h3.find_next("h5")
            ingredient = ws(ws(h5.get_text(" ")).strip("()")) if h5 else ""
            break

    supplements: list[Supplement] = []
    for h3 in soup.find_all("h3", class_="accordion-header"):
        small = h3.find("small")
        sup = ws(small.get_text()).strip("()") if small else ""
        dm = re.search(r"(\d{2}/\d{2}/\d{4})", h3.get_text())
        if not dm:
            continue
        approval = datetime.strptime(dm.group(1), "%m/%d/%Y").date()
        content = h3.find_next_sibling("div")
        entries: list[ChangeEntry] = []
        if content is not None:
            section_h4: Tag | None = None
            sub: Tag | None = None
            for child in content.children:
                if isinstance(child, NavigableString) or not isinstance(child, Tag):
                    continue
                if child.name == "h4":
                    section_h4, sub = child, None
                elif child.name == "strong":
                    sub = child
                elif child.name == "div":
                    entries.append(_parse_entry(section_h4, sub, child))
                    sub = None
        supplements.append(Supplement(approval, sup, entries))
    return SrlcPage(drug_name, application, ingredient.upper(), supplements)


# Sections that can carry a newly labeled adverse reaction or warning. PLR names first,
# then older non-PLR names. Contraindications, Use in Specific Populations, Drug
# Interactions, and patient labeling (PCI/Medication Guide) are excluded: they either don't
# describe new adverse reactions or duplicate the sections above.
SAFETY_SECTIONS = {
    "boxed warning": "boxed_warning",
    "warnings and precautions": "warnings_and_cautions",
    "warnings": "warnings",
    "precautions": "precautions",
    "adverse reactions": "adverse_reactions",
}


def app_key(application: str) -> str:
    """Canonical application number: type + digits without leading zeros (NDA019766 == NDA19766)."""
    m = re.match(r"\s*([A-Za-z]+)[\s-]*0*(\d+)", application or "")
    return f"{m.group(1).upper()}{m.group(2)}" if m else (application or "").strip().upper()


def safety_section(section_name: str) -> str | None:
    name = section_name.lower().strip()
    if name in SAFETY_SECTIONS:
        return SAFETY_SECTIONS[name]
    for key, val in SAFETY_SECTIONS.items():
        if name.startswith(key):
            return val
    return None
