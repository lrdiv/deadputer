from __future__ import annotations

import threading
from typing import Any, Callable, List, Optional

from ..archive import Track
from ..cache import load_year
from ..player import PlayerError
from ..sources import Show, classify, group_shows
from . import theme as T
from .widgets import (ListView, draw_chrome, draw_message, draw_spinner,
                      draw_transport)

FIRST_YEAR, LAST_YEAR = 1965, 1995
KIND_TAG = {"sbd": "SBD", "matrix": "MTX", "aud": "AUD", "unknown": ""}
MONTHS = ("January", "February", "March", "April", "May", "June", "July",
          "August", "September", "October", "November", "December")


class Loader:
    """Run a blocking call on a thread; the UI polls .done each frame."""

    def __init__(self, fn: Callable[[], Any]):
        self.done = False
        self.result: Any = None
        self.error: Optional[str] = None
        threading.Thread(target=self._run, args=(fn,), daemon=True).start()

    def _run(self, fn):
        try:
            self.result = fn()
        except Exception as e:  # network, parse, etc: show, don't crash
            self.error = str(e) or e.__class__.__name__
        self.done = True


class Screen:
    title = ""
    hint = ""

    def update(self, app) -> None: ...
    def handle(self, action: str, app) -> None: ...
    def draw(self, surf, app) -> None: ...


class ListScreen(Screen):
    """Shared plumbing: optional loader -> ListView, with loading/error states."""

    def __init__(self):
        self.view = ListView()
        self.loader: Optional[Loader] = None
        self.error: Optional[str] = None

    def start_loading(self, fn: Callable[[], Any]) -> None:
        self.error = None
        self.loader = Loader(fn)

    def on_loaded(self, result: Any) -> None: ...

    def update(self, app) -> None:
        if self.loader and self.loader.done:
            ld, self.loader = self.loader, None
            if ld.error:
                self.error = ld.error
            else:
                self.on_loaded(ld.result)

    def on_select(self, app) -> None: ...

    def handle(self, action, app):
        if self.loader or self.error:
            if action == "back":
                app.pop()
            return
        if action == "select":
            self.on_select(app)
        elif action == "back":
            app.pop()
        else:
            self.view.handle(action)

    def draw(self, surf, app):
        draw_chrome(surf, app.fonts, self.title, self.hint)
        if self.loader:
            draw_message(surf, app.fonts, "Loading…")
            draw_spinner(surf, T.SIZE[0] // 2, T.HEADER_H + 30 + T.ROW_H + 14)
        elif self.error:
            draw_message(surf, app.fonts, f"Error: {self.error}", T.ERR)
        elif not self.view.items:
            draw_message(surf, app.fonts, "Nothing here")
        else:
            self.view.draw(surf, app.fonts)


class YearsScreen(ListScreen):
    title = "Grateful Dead"
    hint = "Enter open  Tab now playing  Esc quit"

    def __init__(self):
        super().__init__()
        self.view.set_items([(str(y), "") for y in range(FIRST_YEAR, LAST_YEAR + 1)])

    def on_select(self, app):
        app.push(MonthsScreen(int(self.view.items[self.view.sel][0]), app))

    def handle(self, action, app):
        if action == "back":
            return  # root screen
        super().handle(action, app)


class MonthsScreen(ListScreen):
    """The months of a year that have shows, with a show count for each."""
    hint = "Enter open  Bksp back"

    def __init__(self, year: int, app):
        super().__init__()
        self.year = year
        self.title = str(year)
        self.months: List[tuple] = []  # [(month number, [Show, ...]), ...]
        self.start_loading(lambda: group_shows(load_year(app.client, app.cache, year)))

    def on_loaded(self, shows):
        by_month: dict = {}
        for sh in shows:
            m = int(sh.date[5:7])
            if 1 <= m <= 12:
                by_month.setdefault(m, []).append(sh)
        self.months = sorted(by_month.items())  # months without shows stay hidden
        self.view.set_items([
            (MONTHS[m - 1], f"{len(v)} show{'s' if len(v) != 1 else ''}")
            for m, v in self.months])

    def on_select(self, app):
        m, shows = self.months[self.view.sel]
        app.push(ShowsScreen(f"{MONTHS[m - 1]} {self.year}", shows))


class ShowsScreen(ListScreen):
    hint = "Enter open  Bksp back"

    def __init__(self, title: str, shows: List[Show]):
        super().__init__()
        self.title = title
        self.shows = shows
        self.view.set_items([
            (f"{s.date[5:]}  {s.venue or s.location or '?'}",
             KIND_TAG[classify(s.best)]) for s in shows])

    def on_select(self, app):
        app.push(TracksScreen(self.shows[self.view.sel], app))


class TracksScreen(ListScreen):
    hint = "Enter play  R source  Bksp back"

    def __init__(self, show: Show, app):
        super().__init__()
        self.show = show
        self.sources = [show.best] + list(show.alternates)
        self.src = 0
        self.tracks: List[Track] = []
        self._load(app)

    def _load(self, app):
        rec = self.sources[self.src]
        self.title = f"{self.show.date} {KIND_TAG[classify(rec)]}".strip()
        self.view.set_items([])
        self.start_loading(lambda: app.client.tracks(rec.identifier))

    def on_loaded(self, tracks):
        self.tracks = tracks
        self.view.set_items([(f"{t.number}. {t.title}", T.fmt_time(t.length))
                             for t in tracks])

    def handle(self, action, app):
        if action == "source" and not self.loader and len(self.sources) > 1:
            self.src = (self.src + 1) % len(self.sources)
            self._load(app)
        else:
            super().handle(action, app)

    def on_select(self, app):
        rec = self.sources[self.src]
        try:
            app.player.play(self.tracks, start=self.view.sel)
        except PlayerError as e:
            self.error = str(e)
            return
        app.now_playing_info = (self.show, rec)
        app.push(NowPlayingScreen())


class NowPlayingScreen(Screen):
    title = "Now Playing"
    hint = "+/- vol  B bass {}  Bksp back"

    def handle(self, action, app):
        p = app.player
        if action == "bass":
            app.set_bass(not p.bass)
            return
        if action != "back" and not p.running:
            if action in ("pause", "select"):
                self._replay(app)
            return  # transport keys do nothing once mpv has exited
        try:
            if action == "back":
                app.pop()
            elif action == "pause":
                p.toggle_pause()
            elif action == "left":
                p.seek(-10)
            elif action == "right":
                p.seek(10)
            elif action == "next":
                p.next()
            elif action == "prev":
                p.prev()
            elif action == "up" or action == "vol_up":
                p.volume(5)
            elif action == "down" or action == "vol_down":
                p.volume(-5)
            elif action == "select":
                p.toggle_pause()
        except (PlayerError, OSError):
            pass  # mpv went away; the status line shows it
        app.poll_status()

    def _replay(self, app):
        """Restart after the playlist ended (from the top) or mpv died (from
        the track that was playing)."""
        p = app.player
        start = 0 if p.finished else min(app.status.get("index", 0) or 0,
                                         len(p.tracks) - 1)
        try:
            p.play(list(p.tracks), start=start)
            app.status = {}
        except PlayerError:
            pass  # stays on the stopped screen

    def draw(self, surf, app):
        import pygame
        f, w = app.fonts, T.SIZE[0]
        ended = app.player.finished
        draw_chrome(surf, f, self.title, "")
        # the footer holds the transport icons, so the hint sits in the body
        hint = f.small.render(
            self.hint.format("on" if app.player.bass else "off")
            if app.player.running else "Enter replay  Bksp back", True, T.DIM)
        surf.blit(hint, ((w - hint.get_width()) // 2, T.HEADER_H + 74))
        draw_transport(surf, f, app.player.running,
                       app.player.running and not app.status.get("paused"))
        st, tracks = dict(app.status), app.player.tracks
        if ended and tracks:  # the last poll can be up to half a second stale
            st["index"] = len(tracks) - 1
            st["position"] = st["duration"] = st.get("duration") or 1.0
        info = app.now_playing_info
        idx = st.get("index", 0) or 0
        track = tracks[idx] if 0 <= idx < len(tracks) else None
        y = T.HEADER_H + 6
        title = track.title if track else "—"
        surf.blit(f.body.render(T.ellipsize(f.body, title, w - 12), True, T.ACCENT), (6, y))
        if info:
            show, rec = info
            sub = f"{show.date}  {show.venue}"
            surf.blit(f.small.render(T.ellipsize(f.small, sub, w - 12), True, T.FG), (6, y + 20))
            meta = f"track {idx + 1}/{len(tracks)}  {KIND_TAG[classify(rec)]}"
            surf.blit(f.small.render(meta, True, T.DIM), (6, y + 34))
        # progress bar
        pos, dur = st.get("position", 0.0), st.get("duration", 0.0)
        by = T.SIZE[1] - T.FOOTER_H - 34
        pygame.draw.rect(surf, T.BAR_BG, (6, by, w - 12, 6))
        if dur > 0:
            pygame.draw.rect(surf, T.BAR, (6, by, int((w - 12) * min(1.0, pos / dur)), 6))
        surf.blit(f.small.render(f"{T.fmt_time(pos)} / {T.fmt_time(dur)}", True, T.FG), (6, by + 10))
        starting = getattr(app.player, "starting", False)
        spin = False
        if starting:
            state, color = "starting mpv", T.ACCENT
            spin = True
        elif ended:
            state, color = "finished", T.ACCENT
        elif not app.player.running:
            err = getattr(app.player, "error", None)
            state = f"{err} - Enter to retry" if err else "mpv stopped - Enter to resume"
            color = T.ERR
        elif getattr(app.player, "stalled", False):
            state, color = "mpv not responding...", T.ERR
        elif st.get("buffering"):
            state, color = "buffering…", T.ACCENT
            spin = True
        elif st.get("paused"):
            state, color = "paused", T.ACCENT
        else:
            state, color = "playing", T.FG
        if starting or not app.player.running or getattr(app.player, "stalled", False):
            label = state
        else:
            label = f"{state}  vol {int(st.get('volume', 100) or 0)}"
        s = f.small.render(T.ellipsize(f.small, label, w - 12), True, color)
        surf.blit(s, (w - s.get_width() - 6, by + 10))
        if spin:
            draw_spinner(surf, w - s.get_width() - 18, by + 16, 5, color)
