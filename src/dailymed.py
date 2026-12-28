"""DailyMed client for past FDA label versions (used to check whether a label change was new).

DailyMed (National Library of Medicine) keeps every published version of each SPL label.
- spls.json?application_number=NDA021436   -> current SPLs (setids) for an application
- spls/{setid}/history.json                  -> all versions with DailyMed published dates
- drugInfo.cfm?setid=...                     -> page listing a download link per archived version
- getArchivalFile.cfm?archive_id=N           -> zip with that version's SPL XML

All responses are cached on disk (SQLite for JSON/HTML, files for zips) and requests are
throttled to about one per second.
"""
from __future__ import annotations

import io
import json
import re
import time
import zipfile
from dataclasses import dataclass
from datetime import date, datetime
from xml.etree import ElementTree as ET

import requests

from .cache import SQLiteCache
from .config import CACHE_DIR

BASE = "https://dailymed.nlm.nih.gov/dailymed"
ZIP_DIR = CACHE_DIR / "dailymed_zips"

# LOINC section codes for the safety sections (contraindications excluded, as elsewhere).
SAFETY_LOINC = {
    "34066-1": "boxed_warning",
    "43685-7": "warnings_and_cautions",
    "34071-1": "warnings",
    "42232-9": "precautions",
    "34084-4": "adverse_reactions",
}
_NS = {"v3": "urn:hl7-org:v3"}


@dataclass
class Version:
    setid: str
    version: int
    published: date
    archive_id: str | None  # None for the current version (downloaded via getFile)


def padded_application(app: str) -> str:
    """DailyMed wants six digits: NDA19766 -> NDA019766."""
    m = re.match(r"\s*([A-Za-z]+)[\s-]*0*(\d+)", app)
    return f"{m.group(1).upper()}{int(m.group(2)):06d}" if m else app


def _parse_date(s: str) -> date:
    return datetime.strptime(s.strip(), "%b %d, %Y").date()


class DailyMedClient:
    def __init__(self, cache: SQLiteCache | None = None, session: requests.Session | None = None,
                 min_interval: float = 1.0, timeout: float = 90.0):
        self.cache = cache or SQLiteCache(CACHE_DIR / "dailymed.sqlite")
        self.session = session or requests.Session()
        self.min_interval = min_interval
        self.timeout = timeout
        self._last = 0.0
        self.n_requests = 0

    def _get(self, url: str) -> requests.Response:
        for attempt in range(5):
            wait = self.min_interval - (time.monotonic() - self._last)
            if wait > 0:
                time.sleep(wait)
            self._last = time.monotonic()
            try:
                resp = self.session.get(url, timeout=self.timeout)
            except requests.RequestException:
                time.sleep(2 ** attempt)
                continue
            self.n_requests += 1
            if resp.status_code in (429, 500, 502, 503, 504):
                time.sleep(2 ** attempt)
                continue
            return resp
        raise RuntimeError(f"DailyMed request failed after retries: {url}")

    def _cached_text(self, key: str, url: str) -> str:
        hit = self.cache.get(key)
        if hit is not None:
            return hit
        resp = self._get(url)
        resp.raise_for_status()
        self.cache.set(key, resp.text)
        return resp.text

    # ---- metadata ------------------------------------------------------------------------
    def setids_for_application(self, app: str) -> list[dict]:
        a = padded_application(app)
        text = self._cached_text(f"dm:spls:app:{a}", f"{BASE}/services/v2/spls.json?application_number={a}&pagesize=100")
        return json.loads(text).get("data", [])

    def setids_for_name(self, name: str) -> list[dict]:
        """Current SPLs whose drug name matches (generic manufacturers included). Up to 500."""
        out, page = [], 1
        while True:
            q = requests.utils.quote(name)
            text = self._cached_text(f"dm:spls:name:{name}:{page}",
                                     f"{BASE}/services/v2/spls.json?drug_name={q}&name_type=generic&pagesize=100&page={page}")
            d = json.loads(text)
            out.extend(d.get("data", []))
            meta = d.get("metadata", {})
            if page >= int(meta.get("total_pages") or 1) or page >= 5:
                return out
            page += 1

    def versions(self, setid: str) -> list[Version]:
        hist = json.loads(self._cached_text(f"dm:history:{setid}",
                                            f"{BASE}/services/v2/spls/{setid}/history.json?pagesize=100"))
        history = hist.get("data", {}).get("history", [])
        page = self._cached_text(f"dm:druginfo:{setid}", f"{BASE}/drugInfo.cfm?setid={setid}")
        archive = archive_ids_by_version(page)
        out = []
        for h in history:
            v = int(h["spl_version"])
            out.append(Version(setid, v, _parse_date(h["published_date"]), archive.get(v)))
        return sorted(out, key=lambda x: x.published)

    # ---- content -------------------------------------------------------------------------
    def safety_text(self, v: Version) -> dict[str, str]:
        """Safety-section text of one label version (section name -> text)."""
        key = f"dm:safety:{v.setid}:{v.version}"
        hit = self.cache.get(key)
        if hit is not None:
            return hit
        ZIP_DIR.mkdir(parents=True, exist_ok=True)
        path = ZIP_DIR / f"{v.setid}_{v.version}.zip"
        if not path.exists():
            if v.archive_id:
                url = f"{BASE}/getArchivalFile.cfm?archive_id={v.archive_id}"
            else:
                url = f"{BASE}/getFile.cfm?setid={v.setid}&type=zip"
            resp = self._get(url)
            resp.raise_for_status()
            path.write_bytes(resp.content)
        sections = safety_sections_from_zip(path.read_bytes())
        self.cache.set(key, sections)
        return sections


def archive_ids_by_version(html: str) -> dict[int, str]:
    """Map version number -> archive_id from the drugInfo page's label-archive table.

    Each table row reads "<published date> <version> ... download" with the download link
    getArchivalFile.cfm?archive_id=N. The current version has no archive link.
    """
    out: dict[int, str] = {}
    for m in re.finditer(r"<tr\b.*?</tr>", html, flags=re.S | re.I):
        row = m.group(0)
        aid = re.search(r"getArchivalFile\.cfm\?archive_id=(\d+)", row)
        if not aid:
            continue
        cells = [re.sub(r"<[^>]+>", " ", c) for c in re.findall(r"<td\b.*?</td>", row, flags=re.S | re.I)]
        cells = [" ".join(c.split()) for c in cells]
        ver = next((int(c) for c in cells if re.fullmatch(r"\d+", c)), None)
        if ver is not None:
            out[ver] = aid.group(1)
    return out


def safety_sections_from_zip(blob: bytes) -> dict[str, str]:
    with zipfile.ZipFile(io.BytesIO(blob)) as z:
        xml_name = next((n for n in z.namelist() if n.lower().endswith(".xml")), None)
        if xml_name is None:
            return {}
        root = ET.fromstring(z.read(xml_name))
    out: dict[str, list[str]] = {}
    for sec in root.iter("{urn:hl7-org:v3}section"):
        code = sec.find("v3:code", _NS)
        name = SAFETY_LOINC.get(code.get("code")) if code is not None else None
        if name:
            text = " ".join(" ".join(t.split()) for t in sec.itertext() if t.strip())
            out.setdefault(name, []).append(text)
    return {k: " ".join(v) for k, v in out.items()}
