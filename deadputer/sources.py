"""Group recordings into shows and pick the best source for each."""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Dict, List

from .archive import Recording

# Higher is better. Soundboards first, then matrix mixes, then audience tapes.
KIND_RANK = {"sbd": 3, "matrix": 2, "unknown": 1, "aud": 0}
# Low-quality derivatives we never want as the default pick.
_BAD = re.compile(r"\b(dts|tuning|outtakes?|alternative|alt)\b", re.I)


@dataclass
class Show:
    date: str
    venue: str
    location: str
    best: Recording
    alternates: List[Recording]


def classify(rec: Recording) -> str:
    ident = rec.identifier.lower()
    src = rec.source.lower()
    # Identifier tokens are the most reliable signal; the free-text
    # source field is messy.
    tokens = set(re.split(r"[^a-z0-9]+", ident))
    if tokens & {"mtx", "matrix"}:
        return "matrix"
    if tokens & {"sbd", "soundboard"}:
        return "sbd"
    if tokens & {"aud", "audience"}:
        return "aud"
    if re.search(r"\b(matrix|mtx)\b", src):
        return "matrix"
    if re.search(r"\b(sbd|soundboard)\b", src):
        return "sbd"
    if re.search(r"\b(aud|audience)\b", src):
        return "aud"
    return "unknown"


def score(rec: Recording):
    """Sort key: higher is better."""
    penalty = 1 if _BAD.search(rec.identifier) else 0
    # Rating only counts with enough reviews to mean something.
    rating = rec.avg_rating if rec.num_reviews >= 3 else 0.0
    return (-penalty, KIND_RANK[classify(rec)], rating, rec.num_reviews)


def pick_best(recs: List[Recording]) -> Recording:
    return max(recs, key=score)


def group_shows(recs: List[Recording]) -> List[Show]:
    by_date: Dict[str, List[Recording]] = {}
    for r in recs:
        by_date.setdefault(r.date, []).append(r)
    shows = []
    for date in sorted(by_date):
        group = sorted(by_date[date], key=score, reverse=True)
        best = group[0]
        venue = next((r.venue for r in group if r.venue and r.venue != "Various"), best.venue)
        location = next((r.location for r in group if r.location), "")
        shows.append(Show(date, venue, location, best, group[1:]))
    return shows
