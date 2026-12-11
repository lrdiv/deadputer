# Deadputer

A Grateful Dead browser and player for the M5Stack CardputerZero. It streams
shows from the [Internet Archive](https://archive.org/details/GratefulDead)'s
Grateful Dead collection and picks the best available recording of each show.

Browse by year, then month, then show, then track. Audio is streamed by `mpv`, and the UI is
a small pygame app laid out for the CardputerZero's 320×170 screen.

> **Status:** developed and tested on macOS, and the installable package is
> checked on clean arm64 Debian. It has **not been run on a CardputerZero
> yet**. See [Install on the CardputerZero](#install-on-the-cardputerzero) for
> what has and hasn't been verified.

## Install on the CardputerZero

Apps on the CardputerZero are arm64 Debian packages. Installing one drops a
`.desktop` file into `/usr/share/APPLaunch/applications/`, which is how the
launcher (APPLaunch) lists it on the home screen.

```sh
scripts/build-deb.sh            # -> dist/deadputer_0.1.0-1_arm64.deb
scp dist/deadputer_*_arm64.deb pi@<device-ip>:/tmp/
ssh pi@<device-ip> "sudo apt install -y /tmp/deadputer_*_arm64.deb"
```

Use `apt install`, not `dpkg -i`, so the dependencies (`python3-pygame`,
`python3-requests`, `mpv`) get installed too. If the app doesn't appear on the
home screen, or doesn't get keyboard or display access right away, reboot the device (there is no APPLaunch systemd service) so the
launcher re-reads its app list and the new group memberships:

```sh
sudo reboot
```

To do all of that in one step (test, build, copy, install, reboot), run
`scripts/deploy.sh`. It assumes the device answers to the hostname `cardputer`
(with the login user from your ssh config); override with `DEVICE=` and `DEVICE_USER=`. Tests run through
[uv](https://docs.astral.sh/uv/); pass `--skip-tests` to skip them or
`--no-reboot` to leave the device running.

`scripts/build-deb.sh` uses `dpkg-deb` if you have it, otherwise an arm64
Debian container (Docker or OrbStack), so nothing has to be installed on a Mac.
It runs the same packer as the official AppBuilder CI.

**What the package contains**

| Installed to | What |
| --- | --- |
| `/usr/share/APPLaunch/apps/deadputer/` | the Python package (no tests or fixtures) |
| `/usr/share/APPLaunch/bin/deadputer` | launcher script that picks the SDL video driver and logs |
| `/usr/share/APPLaunch/applications/deadputer.desktop` | the home-screen entry |
| `/usr/share/APPLaunch/share/images/deadputer.png` | 48×48 icon |

On the device the launcher script uses KMSDRM, because the Wayland compositor
there (labwc) is a 1920×1080 desktop rather than the 320×170 panel. Elsewhere
it prefers Wayland, then KMSDRM, then offscreen. It writes to `/tmp/deadputer.log`,
which is the first place to look if the app opens and closes at once.
`Esc` on the top-level list returns to the home screen.

To remove it: `sudo apt remove deadputer`.

### What's verified, and what isn't

`scripts/test-deb.sh [bookworm|trixie]` installs the package in a clean arm64
Debian container and checks, as an unprivileged user:

- `apt install` resolves the dependencies; the `.desktop` file, launcher and
  icon exist and the `Exec=` and `Icon=` paths resolve
- the app starts and keeps running with a headless SDL driver and logs no errors
- driver selection: offscreen with no display, Wayland when a socket exists
- the full test suite passes against Debian's own pygame
- `apt remove` leaves nothing behind

**Not verified: anything that needs the real device.** In particular:

- whether APPLaunch picks up the new entry without a restart
- whether SDL gets a display under APPLaunch, and that the keypad produces the
  key events the app expects (if keys behave differently, edit `KEYMAP` in
  `deadputer/ui/input.py`)
- sound: mpv uses its default output; if there's none, add
  `--audio-device=...` (see `mpv --audio-device=help`) in `Player.play`
- performance on the CM0's CPU and 512 MB of RAM

The packaging follows the official
[AppBuilder](https://github.com/CardputerZero/AppBuilder) and
[template](https://github.com/CardputerZero/template) repos. The package's
maintainer in `packaging/meta.env` is a placeholder; set a real one before
publishing the package anywhere public.

## Develop on your computer

Requires Python 3.9+ (the version Debian bookworm ships on the device) and [mpv](https://mpv.io).

```sh
# macOS
brew install mpv

# Debian / Raspberry Pi OS
sudo apt install mpv python3-venv libsdl2-2.0-0

python3 -m venv .venv
.venv/bin/pip install -e '.[dev]'
```

## Run

```sh
.venv/bin/python -m deadputer                 # desktop window, 4x scale
.venv/bin/python -m deadputer --scale 6       # bigger window
.venv/bin/python -m deadputer --fullscreen    # fill the display (what the launcher uses)
```

If mpv is missing you can still browse; trying to play shows an error.

## Controls

The CardputerZero keyboard has no arrow keys, so its fn-layer arrows
(`;` `.` `,` `/`) are bound alongside the normal arrows.

| Key | Action |
| --- | --- |
| `↑` `↓` or `;` `.` | Move in lists. `Page Up` / `Page Down` jump a page |
| `Enter` | Open the year, month or show, or play the selected track |
| `Backspace` | Back (does nothing on the top-level list) |
| `Esc` | Back; on the top-level list, quit the app |
| `R` | On a track list: cycle through the show's other recordings |
| `Tab` | Jump back to Now Playing while something is playing |
| `Space` | Pause / resume |
| `←` `→` or `,` `/` | Seek −10s / +10s |
| `E` / `W` | Next / previous track (`W` restarts the track if it's more than 3s in) |
| `D` / `S` (or `+` `-`, `↑` `↓`) | Volume up / down, on the Now Playing screen |
| `Q` | Quit from anywhere |

Each show is tagged by recording type, **SBD** (soundboard), **MTX** (matrix
mix) or **AUD** (audience), and the picker prefers them in that order.

### When playback ends

After the last track, the Now Playing screen shows **finished**. `Enter`
replays the show from track 1, and `Backspace` goes back to the track list. If
mpv dies partway through, the screen says so and `Enter` resumes at the
track that was playing.

## How the best recording is chosen

archive.org usually holds many recordings of one show. `deadputer/sources.py`
groups them by date and ranks each group:

1. Junk is penalized: DTS mixes, tuning tapes, outtakes, "alternative" cuts.
2. Then type: soundboard > matrix > unknown > audience.
3. Then rating, but only counted when the recording has at least 3 reviews.
4. Then review count.

The type comes mainly from tokens in the archive.org identifier (`sbd`, `mtx`,
`aud`), because the free-text `source` field is messy and often empty.
Shows with few reviews have a weak ranking. Press `S` to try another source.

## Project layout

```
deadputer/
  archive.py   archive.org search + metadata client
  sources.py   group recordings into shows, pick the best one
  player.py    mpv wrapper (JSON IPC over a unix socket); blocking
  async_player.py  worker-thread facade the UI uses, so mpv can never block a frame
  cache.py     on-disk JSON cache of year listings (~/.cache/deadputer)
  main.py      command-line entry point
  ui/
    app.py       main loop, screen stack, scaling to the window
    screens.py   Years, Months, Shows, Tracks, Now Playing
    widgets.py   list view, header/footer, messages
    input.py     key -> action map (edit this for new hardware keys)
    theme.py     colors, fonts, the 320x170 logical size
packaging/       meta.env, stage.sh, launcher.sh, postinst/prerm, icon.png
tests/           pytest; fixtures are real archive.org responses
scripts/
  deploy.sh          test, build, install on the device over ssh, reboot
  build-deb.sh       build dist/deadputer_<version>_arm64.deb
  test-deb.sh        install + check that .deb in a clean Debian container
  pack-deb.sh        vendored official packer (see its header for our 2 edits)
  container-check.sh the checks test-deb.sh runs inside the container
  make_icon.py       regenerate packaging/icon.png
  smoke_player.py    streams a few seconds of a show to exercise mpv
```

Year listings are cached for 7 days so browsing is fast. If you're offline,
stale cache entries are used instead of failing. Audio is never cached.

## Tests

```sh
just test    # or: uv run --extra dev pytest
```

The tests need no network and no mpv: the data layer runs against saved
archive.org responses, and the player is tested against a fake socket. The UI
tests run headless (`SDL_VIDEODRIVER=dummy`). `tests/test_packaging.py` checks
that the package contents, versions and scripts stay consistent.

To check the real thing end to end (network and audio):

```sh
just smoke
```

## If mpv stalls

All mpv communication runs on one worker thread (`async_player.py`). The UI
only queues commands and reads the latest status snapshot, so a frozen or slow
mpv never freezes the screen. If mpv stops answering for about 3 seconds, Now
Playing shows **mpv not responding…**, and it recovers by itself when mpv does.

While mpv is unresponsive, the first key press is sent but the rest are
dropped, since stale input is no use after a pause. mpv may run that first
command once it wakes up.

## Known limits

- No search, favorites, or offline playback yet.
- Years are fixed to 1965–1995.
- Recordings archive.org files with a month but no day (e.g. `gd1970-07-00…`)
  appear under that month but are dated the 1st (`07-01`), which is
  a placeholder, not the real date. Recordings with no month or day at all
  (`gd1977-00-00…`: tuning tapes, interviews, radio spots) are left out.
- Recordings are streamed as the archive's MP3 derivatives (`VBR MP3`).
  Recordings without one show an empty track list.

## Disclaimer and license

Deadputer is an unofficial hobby project. It is not affiliated with or endorsed
by the Grateful Dead, the Internet Archive or M5Stack. It stores no audio: it
streams recordings from the Internet Archive's Grateful Dead collection, under
whatever terms the Archive and its uploaders set. "Grateful Dead" is a
trademark of its owners.

The code is released under the [MIT License](LICENSE). See
[THIRD_PARTY.md](THIRD_PARTY.md) for the vendored packer script.
