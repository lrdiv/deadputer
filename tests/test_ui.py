"""Drive the UI headless with fixture data and a fake player."""
import json
import os
import time
from pathlib import Path

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import pygame
import pytest

from deadputer.archive import parse_search, parse_tracks
from deadputer.cache import JsonCache
from deadputer.player import PlayerError
from deadputer.ui import theme as T
from deadputer.ui.app import App
from deadputer.ui.screens import (MonthsScreen, NowPlayingScreen, ShowsScreen,
                                   TracksScreen, YearsScreen)

FIX = Path(__file__).parent / "fixtures"


class FakeClient:
    def search_year(self, year):
        return parse_search(json.loads((FIX / "search_1977.json").read_text()))

    def tracks(self, identifier):
        return parse_tracks(json.loads((FIX / "meta_cornell.json").read_text()), identifier)


class FakePlayer:
    def __init__(self):
        self.running = False
        self.finished = False
        self.crashed = False
        self.starting = False
        self.stalled = False   # explicit: __getattr__ below would make these truthy
        self.error = None
        self.tracks = []
        self.calls = []
        self.bass = False
        self._status = {"index": 0, "position": 83.0, "duration": 381.0,
                        "paused": False, "buffering": False, "volume": 100}

    def play(self, tracks, start=0):
        self.tracks, self.running = tracks, True
        self._status["index"] = start
        self.calls.append(("play", start))

    def status(self):
        return dict(self._status)

    def set_bass(self, on):
        self.bass = on

    def stop(self):
        self.running = False

    def __getattr__(self, name):  # toggle_pause, seek, next, prev, volume
        return lambda *a: self.calls.append((name,) + a)


def key(k):
    return pygame.event.Event(pygame.KEYDOWN, key=k)


def wait_loaded(app):
    for _ in range(200):
        app.update()
        if not getattr(app.screen, "loader", None):
            return
        time.sleep(0.01)
    raise AssertionError("loader never finished")


@pytest.fixture
def app(tmp_path):
    a = App(client=FakeClient(), player=FakePlayer(), cache=JsonCache(tmp_path))
    yield a
    pygame.quit()


def open_show(app, year="1977", month="May", date="05-08"):
    """Drive Years -> Months -> Shows -> Tracks for one show."""
    items = lambda: [t for t, _ in app.screen.view.items]
    app.screen.view.sel = items().index(year)
    press(app, pygame.K_RETURN); wait_loaded(app)
    assert isinstance(app.screen, MonthsScreen)
    app.screen.view.sel = items().index(month)
    press(app, pygame.K_RETURN)
    assert isinstance(app.screen, ShowsScreen)
    app.screen.view.sel = [t.split()[0] for t in items()].index(date)
    press(app, pygame.K_RETURN); wait_loaded(app)
    assert isinstance(app.screen, TracksScreen)


def press(app, *keys):
    for k in keys:
        app.handle_event(key(k))
        app.update()


def test_browse_to_playback(app):
    assert isinstance(app.screen, YearsScreen)
    open_show(app)
    assert len(app.screen.view.items) == 20
    press(app, pygame.K_DOWN, pygame.K_DOWN, pygame.K_RETURN)
    assert isinstance(app.screen, NowPlayingScreen)
    assert app.player.calls[0] == ("play", 2)
    press(app, pygame.K_SPACE, pygame.K_RIGHT, pygame.K_e)
    names = [c[0] for c in app.player.calls]
    assert names[1:] == ["toggle_pause", "seek", "next"]
    # Now Playing -> Tracks -> Shows -> Months -> Years
    press(app, *[pygame.K_BACKSPACE] * 4)
    assert isinstance(app.screen, YearsScreen)
    press(app, pygame.K_BACKSPACE)  # root: no-op, no crash
    assert app.running


def test_number_row_transport_keys(app):
    open_show(app)
    press(app, pygame.K_RETURN)
    press(app, pygame.K_4, pygame.K_5, pygame.K_6, pygame.K_7, pygame.K_8)
    assert app.player.calls[1:] == [("prev",), ("seek", -10), ("toggle_pause",),
                                    ("seek", 10), ("next",)]
    app.player.running = False  # 6 replays once playback has stopped
    press(app, pygame.K_6)
    assert app.player.calls[-1][0] == "play"
    app.draw(pygame.Surface(T.SIZE))


def test_months_list_counts_and_hides_empty_months(app):
    app.screen.view.sel = [t for t, _ in app.screen.view.items].index("1977")
    press(app, pygame.K_RETURN); wait_loaded(app)
    months = app.screen
    assert isinstance(months, MonthsScreen) and months.title == "1977"
    names = [t for t, _ in months.view.items]
    assert names == [n for n in MONTHS_ORDER if n in names]  # chronological
    assert "May" in names
    # the count tag matches the real number of shows that month
    may = dict(months.months)[5]
    assert dict(months.view.items)["May"] == f"{len(may)} shows"
    assert all(s.date.startswith("1977-05") for s in may)
    # every show in the year lands in exactly one month
    total = sum(len(v) for _, v in months.months)
    from deadputer.sources import group_shows
    assert total == len(group_shows(FakeClient().search_year(1977)))
    assert all(len(v) > 0 for _, v in months.months)


def test_month_selection_survives_going_back(app):
    open_show(app)
    press(app, pygame.K_BACKSPACE, pygame.K_BACKSPACE)  # Tracks, Shows
    assert isinstance(app.screen, MonthsScreen)
    assert app.screen.view.items[app.screen.view.sel][0] == "May"
    press(app, pygame.K_RETURN)
    assert app.screen.title == "May 1977"


MONTHS_ORDER = ["January", "February", "March", "April", "May", "June", "July",
                "August", "September", "October", "November", "December"]


def test_error_state_and_back(tmp_path):
    class Boom(FakeClient):
        def search_year(self, year):
            raise OSError("no network")

    a = App(client=Boom(), player=FakePlayer(), cache=JsonCache(tmp_path))
    press(a, pygame.K_RETURN)
    wait_loaded(a)
    assert a.screen.error == "no network"
    a.draw(pygame.Surface(T.SIZE))
    press(a, pygame.K_BACKSPACE)
    assert isinstance(a.screen, YearsScreen)
    pygame.quit()


def test_missing_mpv_shows_error_not_crash(tmp_path, monkeypatch):
    monkeypatch.setattr("shutil.which", lambda _: None)
    a = App(client=FakeClient(), cache=JsonCache(tmp_path))
    open_show(a)
    press(a, pygame.K_RETURN)
    assert isinstance(a.screen, TracksScreen) and "mpv" in a.screen.error
    pygame.quit()


def test_source_cycling_loads_a_different_recording(app):
    asked = []
    orig = app.client.tracks
    app.client.tracks = lambda ident: (asked.append(ident), orig(ident))[1]
    open_show(app)
    press(app, pygame.K_r); wait_loaded(app)
    assert app.screen.src == 1
    assert len(asked) == 2 and asked[0] != asked[1]
    assert asked[1] == app.screen.sources[1].identifier


def test_escape_goes_back_and_quits_only_from_the_top(app):
    open_show(app)                                   # Tracks screen
    press(app, pygame.K_ESCAPE)
    assert isinstance(app.screen, ShowsScreen) and app.running
    press(app, pygame.K_ESCAPE, pygame.K_ESCAPE)     # Shows -> Months -> Years
    assert isinstance(app.screen, YearsScreen) and app.running
    press(app, pygame.K_BACKSPACE)                   # Backspace never quits
    assert app.running
    press(app, pygame.K_ESCAPE)                      # Esc at the root leaves the app
    assert not app.running


def test_spinner_while_mpv_starting(app):
    open_show(app)
    press(app, pygame.K_RETURN)
    assert isinstance(app.screen, NowPlayingScreen)
    app.player.starting = True
    surf = pygame.Surface(T.SIZE)
    app.draw(surf)
    a = pygame.image.tostring(surf, "RGB")
    time.sleep(0.2)                      # the spinner head moves with time
    app.draw(surf)
    assert pygame.image.tostring(surf, "RGB") != a
    app.player.starting = False


@pytest.mark.parametrize("name", ["SIGHUP", "SIGINT", "SIGTERM"])
def test_signals_leave_the_main_loop_and_shut_down(app, monkeypatch, name):
    import signal
    sig = getattr(signal, name)
    old = {s: signal.getsignal(s) for s in (signal.SIGHUP, signal.SIGINT, signal.SIGTERM)}
    monkeypatch.setattr(app, "update", lambda: os.kill(os.getpid(), sig))
    try:
        app.run(scale=1)
    finally:
        for s, handler in old.items():
            signal.signal(s, handler)
    assert not app.running and ("close",) in app.player.calls


def test_b_toggles_bass_and_it_is_remembered(app):
    open_show(app)
    press(app, pygame.K_RETURN)
    assert not app.player.bass
    press(app, pygame.K_b)
    assert app.player.bass
    again = App(client=FakeClient(), player=FakePlayer(), cache=app.cache)
    assert again.player.bass
    press(app, pygame.K_b)
    assert not app.player.bass
    assert not App(client=FakeClient(), player=FakePlayer(), cache=app.cache).player.bass
