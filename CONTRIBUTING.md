# Contributing to Deadputer

Thanks for helping out. Bug reports, fixes and reports from real hardware are all
welcome.

## Setup

Requires Python 3.9+ (the version Debian bookworm ships on the device) and
[mpv](https://mpv.io). [just](https://github.com/casey/just) and
[uv](https://docs.astral.sh/uv/) are optional but used by the recipes below.

```sh
# macOS
brew install mpv

# Debian / Raspberry Pi OS
sudo apt install mpv python3-venv libsdl2-2.0-0

python3 -m venv .venv
.venv/bin/pip install -e '.[dev]'
.venv/bin/python -m deadputer
```

## Tests

```sh
just test    # or: uv run --extra dev pytest
```

The tests need no network and no mpv: the data layer runs against saved
archive.org responses, and the player is tested against a fake socket. The UI
tests run headless (`SDL_VIDEODRIVER=dummy`). `tests/test_packaging.py` checks
that the package contents, versions and scripts stay consistent. CI runs the
same suite on every push and pull request.

To check the real thing end to end (network and audio):

```sh
just smoke
```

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

### How mpv is driven

All mpv communication runs on one worker thread (`async_player.py`). The UI
only queues commands and reads the latest status snapshot, so a frozen or slow
mpv never freezes the screen. If mpv stops answering for about 3 seconds, Now
Playing shows **mpv not responding…**, and it recovers when mpv does.

While mpv is unresponsive, the first key press is sent but the rest are
dropped, since stale input is no use after a pause. mpv may run that first
command once it wakes up.

## Building and installing the package

`scripts/build-deb.sh` uses `dpkg-deb` if you have it, otherwise an arm64
Debian container (Docker or OrbStack), so nothing has to be installed on a Mac.
It runs the same packer as the official
[AppBuilder](https://github.com/CardputerZero/AppBuilder) CI, and the packaging
follows its [template](https://github.com/CardputerZero/template) repo.

`scripts/test-deb.sh [bookworm|trixie]` installs the package in a clean arm64
Debian container and checks, as an unprivileged user:

- `apt install` resolves the dependencies; the `.desktop` file, launcher and
  icon exist and the `Exec=` and `Icon=` paths resolve
- the app starts and keeps running with a headless SDL driver and logs no errors
- driver selection: an error with no display, Wayland when a socket exists
- the full test suite passes against Debian's own pygame
- `apt remove` leaves nothing behind

**What the package contains**

| Installed to | What |
| --- | --- |
| `/usr/share/APPLaunch/apps/deadputer/` | the Python package (no tests or fixtures) |
| `/usr/share/APPLaunch/bin/deadputer` | launcher script that picks the SDL video driver and logs |
| `/usr/share/APPLaunch/applications/deadputer.desktop` | the home-screen entry |
| `/usr/share/APPLaunch/share/images/deadputer.png` | 48×48 icon |

On the device the launcher script uses KMSDRM, because the Wayland compositor
there (labwc) is a 1920×1080 desktop rather than the 320×170 panel. Elsewhere
it prefers Wayland, then KMSDRM, and exits with an error if there is no
display. It logs to `/tmp/deadputer-<uid>.log`.

The package's maintainer in `packaging/meta.env` is a placeholder; set a real
one before publishing the package anywhere public.

## Deploying to a device

`scripts/deploy.sh` does it all in one step: test, build, copy, install,
reboot. It assumes the device answers to the hostname `cardputer` (with the
login user from your ssh config); override with `DEVICE=` and `DEVICE_USER=`.
Pass `--skip-tests` to skip the tests or `--no-reboot` to leave the device
running.

## Pull requests

- Keep changes focused, and add or update tests where it makes sense.
- Run `just test` (and `just test-deb` if you touched packaging) first.
- If you test on a real CardputerZero, say what you ran and what worked.
