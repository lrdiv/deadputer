"""archive.org client for the Grateful Dead collection."""
from __future__ import annotations

import html
import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

import requests

BASE = "https://archive.org"
COLLECTION = "GratefulDead"
USER_AGENT = "deadputer/0.1 (unofficial Grateful Dead player for CardputerZero; +https://github.com/lrdiv/Deadputer)"
FIELDS = ["identifier", "date", "venue", "coverage", "avg_rating",
          "num_reviews", "source", "title"]
TIMEOUT = 20


@dataclass
class Recording:
    identifier: str
    date: str  # YYYY-MM-DD
    venue: str = ""
    location: str = ""
    avg_rating: float = 0.0
    num_reviews: int = 0
    source: str = ""


@dataclass
class Track:
    number: int
    title: str
    length: float  # seconds
    url: str


# Items with a completely unknown date are filed as e.g. "gd1977-00-00..." and
# archive.org normalizes their `date` to January 1st. They can't be placed in
# any month, so listing them would invent a phantom January show. (Items with
# only the day unknown, e.g. "gd1970-07-00...", are kept; see group_shows.)
_PLACEHOLDER_DATE = re.compile(r"\d{2,4}-00-00(?!\d)")


def _first(v: Any) -> Any:
    """archive.org sometimes returns lists for multi-valued fields."""
    if isinstance(v, list):
        return v[0] if v else None
    return v


def _num(v: Any, cast=float, default=0):
    try:
        return cast(_first(v))
    except (TypeError, ValueError):
        return default


def parse_search(payload: Dict[str, Any]) -> List[Recording]:
    out: List[Recording] = []
    for d in payload.get("response", {}).get("docs", []):
        ident = _first(d.get("identifier"))
        date = str(_first(d.get("date")) or "")[:10]
        if not ident or not re.match(r"\d{4}-\d{2}-\d{2}$", date):
            continue
        if _PLACEHOLDER_DATE.search(ident):
            continue
        out.append(Recording(
            identifier=ident,
            date=date,
            venue=str(_first(d.get("venue")) or ""),
            location=str(_first(d.get("coverage")) or ""),
            avg_rating=_num(d.get("avg_rating"), float, 0.0),
            num_reviews=_num(d.get("num_reviews"), int, 0),
            source=str(_first(d.get("source")) or ""),
        ))
    return out


def _parse_length(v: Any) -> float:
    s = str(_first(v) or "")
    if ":" in s:
        secs = 0.0
        for part in s.split(":"):
            secs = secs * 60 + _num(part, float, 0.0)
        return secs
    return _num(s, float, 0.0)


# Disc (or set) and track number in names like "gd77-05-08eaton-d1t01.mp3".
_DISC_TRACK = re.compile(r"[ds](\d+)t(\d+)", re.I)


def parse_tracks(payload: Dict[str, Any], identifier: str) -> List[Track]:
    """Build the track list from an item's MP3 derivatives.

    Some items carry two copies of each song (``d1t02.mp3`` and
    ``d1t02_vbr.mp3``), one whose title is escaped (``Franklin\\'s``, ``\\>`` or
    ``&#39;``) and one clean. Titles are unescaped, and copies with the same
    track number and title are collapsed into one.
    """
    files = [f for f in payload.get("files", []) if f.get("format") == "VBR MP3"]
    marks = [_DISC_TRACK.search(f["name"]) for f in files]
    # Only order by disc if every file says which one it is on.
    by_disc = all(marks)
    by_key: Dict[Any, Track] = {}
    for i, (f, mark) in enumerate(zip(files, marks)):
        name = f["name"]
        title = html.unescape(str(_first(f.get("title")) or name))
        title = re.sub(r"\\(.)", r"\1", title).strip()
        disc = int(mark.group(1)) if by_disc else 0
        number = _num(f.get("track"), int, int(mark.group(2)) if mark else i + 1)
        key = (disc, number, title.casefold())
        if key in by_key:
            continue
        by_key[key] = Track(
            number=number,
            title=title,
            length=_parse_length(f.get("length")),
            url=f"{BASE}/download/{identifier}/{requests.utils.quote(name)}",
        )
    tracks = [by_key[k] for k in sorted(by_key, key=lambda k: k[:2])]
    if len({t.number for t in tracks}) < len({k[:2] for k in by_key}):
        for n, track in enumerate(tracks, 1):  # numbering restarted on each disc
            track.number = n
    return tracks


class ArchiveClient:
    def __init__(self, session: Optional[requests.Session] = None):
        self.session = session or requests.Session()
        self.session.headers.setdefault("User-Agent", USER_AGENT)

    def _get_json(self, url: str, params: Optional[dict] = None) -> Dict[str, Any]:
        r = self.session.get(url, params=params, timeout=TIMEOUT)
        r.raise_for_status()
        return r.json()

    def search_year(self, year: int) -> List[Recording]:
        params = [("q", f"collection:{COLLECTION} AND year:{year}"),
                  ("sort[]", "date asc"), ("rows", 2000), ("output", "json")]
        params += [("fl[]", f) for f in FIELDS]
        payload = self._get_json(f"{BASE}/advancedsearch.php", params)
        if "response" not in payload:  # an error reply, not an empty year
            raise ValueError("archive.org search failed")
        return parse_search(payload)

    def tracks(self, identifier: str) -> List[Track]:
        payload = self._get_json(f"{BASE}/metadata/{identifier}")
        return parse_tracks(payload, identifier)
