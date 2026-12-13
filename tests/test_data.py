import json
from pathlib import Path

import pytest

from deadputer.archive import ArchiveClient, Recording, parse_search, parse_tracks
from deadputer.cache import JsonCache, load_year
from deadputer.sources import classify, group_shows

FIX = Path(__file__).parent / "fixtures"


def _recs():
    return parse_search(json.loads((FIX / "search_1977.json").read_text()))


def test_parse_search_handles_missing_fields():
    recs = _recs()
    assert len(recs) > 300
    assert all(len(r.date) == 10 for r in recs)
    assert any(r.avg_rating == 0.0 for r in recs)


def test_cornell_picks_a_good_source():
    shows = {s.date: s for s in group_shows(_recs())}
    cornell = shows["1977-05-08"]
    assert classify(cornell.best) in ("sbd", "matrix")
    assert cornell.best.num_reviews >= 3
    assert cornell.alternates


def test_shows_sorted_by_date():
    dates = [s.date for s in group_shows(_recs())]
    assert dates == sorted(dates) and len(dates) == len(set(dates))


def test_parse_tracks():
    payload = json.loads((FIX / "meta_cornell.json").read_text())
    tracks = parse_tracks(payload, "gd77-05-08.sbd.hicks.4982.sbeok.shnf")
    assert len(tracks) == 20
    assert tracks[0].title == "Minglewood Blues"
    assert abs(tracks[0].length - 381) < 1
    assert tracks[0].url.endswith("gd77-05-08eaton-d1t01.mp3")
    assert [t.number for t in tracks] == sorted(t.number for t in tracks)


def test_placeholder_dated_items_are_not_shows():
    recs = _recs()
    assert not any("-00-00" in r.identifier for r in recs)
    # the "gd1977-00-00" tuning tape used to create a phantom January show
    assert not any(r.date.startswith("1977-01") for r in recs)
    assert not any(s.date.startswith("1977-01") for s in group_shows(recs))


def test_placeholder_filter_keeps_real_dates():
    from deadputer.archive import _PLACEHOLDER_DATE as P
    assert P.search("gd1977-00-00.125546.tuning.murphy.flac")
    assert P.search("gd77-00-00.sbd.something")
    # month known, day unknown: a real recording, so it must be kept
    assert not P.search("gd1970-07-00.aud.miller.106571.flac16")
    assert not P.search("gd1977-05-08.sbd.cantor.sacks.266.shnf")
    assert not P.search("gd77-05-08.sbd.hicks.4982.sbeok.shnf")
    assert not P.search("gd1995-07-09.sbd.miller.100.flac16")


def test_parse_tracks_unescapes_and_dedupes_entity_copies():
    from deadputer.archive import parse_tracks
    payload = {"files": [
        {"name": "a.mp3", "format": "VBR MP3", "track": "1",
         "title": "Don&#39;t Ease Me In", "length": "180.2"},
        {"name": "b.mp3", "format": "VBR MP3", "track": "1",
         "title": "Don't Ease Me In", "length": "180.4"},
        {"name": "c.mp3", "format": "VBR MP3", "track": "2",
         "title": "Truckin&amp;Jam", "length": "300"},
    ]}
    tracks = parse_tracks(payload, "x")
    assert [t.title for t in tracks] == ["Don't Ease Me In", "Truckin&Jam"]


def test_parse_tracks_collapses_backslash_escaped_vbr_copies():
    from deadputer.archive import parse_tracks
    payload = {"files": [
        {"name": "d1t02.mp3", "format": "VBR MP3", "track": "02",
         "title": "Franklin's Tower", "length": "13:25"},
        {"name": "d1t02_vbr.mp3", "format": "VBR MP3", "track": "02",
         "title": "Franklin\\'s Tower", "length": "13:25"},
        {"name": "d1t01_vbr.mp3", "format": "VBR MP3", "track": "01",
         "title": "Help on the Way \\>", "length": "12:50"},
        {"name": "d1t01.mp3", "format": "VBR MP3", "track": "01",
         "title": "Help on the Way >", "length": "12:50"},
    ]}
    tracks = parse_tracks(payload, "x")
    assert [t.title for t in tracks] == ["Help on the Way >", "Franklin's Tower"]


def _mp3(name, track, title):
    return {"name": name, "format": "VBR MP3", "track": track, "title": title,
            "length": "1"}


def test_per_disc_numbering_keeps_every_song_in_disc_order():
    tracks = parse_tracks({"files": [
        _mp3("x-d1t1.mp3", "1", "Tuning"), _mp3("x-d1t2.mp3", "2", "Bertha"),
        _mp3("x-d2t1.mp3", "1", "Tuning"), _mp3("x-d2t2.mp3", "2", "Dark Star"),
    ]}, "x")
    assert [t.title for t in tracks] == ["Tuning", "Bertha", "Tuning", "Dark Star"]
    assert [t.number for t in tracks] == [1, 2, 3, 4]


def test_untagged_vbr_copies_collapse_by_filename_number():
    tracks = parse_tracks({"files": [
        _mp3("d1t01.mp3", None, "Bertha"), _mp3("d1t01_vbr.mp3", None, "Bertha"),
    ]}, "x")
    assert [(t.number, t.title) for t in tracks] == [(1, "Bertha")]


class _Search:
    def __init__(self, result):
        self.result, self.calls = result, 0

    def search_year(self, year):
        self.calls += 1
        return self.result


def test_empty_year_is_not_cached(tmp_path):
    client, cache = _Search([]), JsonCache(tmp_path)
    load_year(client, cache, 1977)
    load_year(client, cache, 1977)
    assert client.calls == 2


@pytest.mark.parametrize("bad", [[], 7, {"a": 1},
                                 [{"identifier": "x", "date": "d", "new": 1}]])
def test_unusable_cache_entry_is_refetched(tmp_path, bad):
    cache = JsonCache(tmp_path)
    cache.set("year-1977", bad)
    good = [Recording("id", "1977-05-08")]
    assert load_year(_Search(good), cache, 1977) == good
    assert load_year(_Search([]), cache, 1977) == good  # rewritten
    assert not list(tmp_path.glob("*.tmp"))


def test_search_error_reply_raises():
    client = ArchiveClient()
    client._get_json = lambda *a: {"error": "backend unavailable"}
    with pytest.raises(ValueError):
        client.search_year(1977)
