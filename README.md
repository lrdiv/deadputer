# Deadputer

A Grateful Dead browser and player for the M5Stack CardputerZero. It streams
shows from the [Internet Archive](https://archive.org/details/GratefulDead)'s
Grateful Dead collection and picks the best available recording of each show.

Browse by year, then month, then show, then track. Audio is streamed by
[`mpv`](https://mpv.io), and the UI is a small pygame app laid out for the
CardputerZero's 320×170 screen. It also runs in a desktop window on macOS and
Linux.

<p>
  <img src="screenshot/01_select-year.png" alt="Select a year" width="240">&nbsp;&nbsp;
  <img src="screenshot/02_select-show.png" alt="Select a show" width="240">&nbsp;&nbsp;
  <img src="screenshot/03_select-track.png" alt="Select a track" width="240">&nbsp;&nbsp;
  <img src="screenshot/04_now-playing.png" alt="Now playing" width="240">
</p>

## Install on the CardputerZero

Apps on the CardputerZero are arm64 Debian packages. Installing one adds an
entry to the launcher (APPLaunch) on the home screen.

Build the package on your computer (needs `dpkg-deb`, or Docker/OrbStack on a
Mac), copy it to the device and install it:

```sh
git clone https://github.com/lrdiv/deadputer.git
cd deadputer
scripts/build-deb.sh            # -> dist/deadputer_0.1.0-1_arm64.deb
scp dist/deadputer_*_arm64.deb pi@<device-ip>:/tmp/
ssh pi@<device-ip> "sudo apt install -y /tmp/deadputer_*_arm64.deb"
```

Use `apt install`, not `dpkg -i`, so the dependencies (`python3-pygame`,
`python3-requests`, `mpv`) are installed too. If the app doesn't appear on the
home screen, or can't get keyboard or display access, reboot the device so the
launcher re-reads its app list and your new group memberships:

```sh
sudo reboot
```

To remove it: `sudo apt remove deadputer`.

If the app opens and closes at once, check `/tmp/deadputer-<uid>.log` on the
device (`ls /tmp/deadputer-*.log`).

## Run on a desktop

Requires Python 3.9+ and [mpv](https://mpv.io).

```sh
# macOS
brew install mpv

# Debian / Ubuntu / Raspberry Pi OS
sudo apt install mpv python3-venv libsdl2-2.0-0

git clone https://github.com/lrdiv/deadputer.git
cd deadputer
python3 -m venv .venv
.venv/bin/pip install .

.venv/bin/python -m deadputer                 # desktop window, 4x scale
.venv/bin/python -m deadputer --scale 6       # bigger window
.venv/bin/python -m deadputer --fullscreen    # fill the display
```

If mpv is missing you can still browse; trying to play shows an error.

## Controls

The CardputerZero keyboard has no arrow keys, so its fn-layer arrows
(`;` `.` `,` `/`) are bound alongside the normal arrows. The letters `F` `X`
`Z` `C` also work as up / down / left / right.

**Everywhere**

| Key | Action |
| --- | --- |
| `↑` `↓` or `;` `.` (or `F` `X`) | Move in lists. `Page Up` / `Page Down` jump a page |
| `Enter` | Open the year, month or show, or play the selected track |
| `Backspace` | Back (does nothing on the top-level list) |
| `Esc` | Back; on the top-level list, quit the app |
| `Tab` | Jump to Now Playing while something is playing |
| `Q` | Quit from anywhere |

**Track list**

| Key | Action |
| --- | --- |
| `R` | Cycle through the show's other recordings |

**Now Playing**

| Key | Action |
| --- | --- |
| `6`, `Space` or `Enter` | Pause / resume (`Enter` replays when playback has ended) |
| `5` / `7`, `←` `→` or `,` `/` (or `Z` `C`) | Seek −10s / +10s |
| `8` / `4` or `E` / `W` | Next / previous track (`4` or `W` restarts the track if it's more than 3s in) |
| `D` `=` `+` or `↑` `;` `F` | Volume up |
| `S` `-` or `↓` `.` `X` | Volume down |
| `B` | Bass boost on / off (off at first, then remembered) |

The bottom of Now Playing labels `4` to `8` with icons for previous track,
seek back, play/pause, seek forward and next track.

Each show is tagged by recording type, **SBD** (soundboard), **MTX** (matrix
mix) or **AUD** (audience), and the picker prefers them in that order.

### When playback ends

After the last track, the Now Playing screen shows **finished**. `Enter` or `6`
replays the show from track 1, and `Backspace` goes back to the track list. If
mpv dies partway through, the screen says so and `Enter` resumes at the
track that was playing. If mpv stops answering, Now Playing shows **mpv not
responding…** and recovers by itself when mpv does.

## How the best recording is chosen

archive.org usually holds many recordings of one show. Deadputer groups them
by date and ranks each group:

1. Junk is penalized: DTS mixes, tuning tapes, outtakes, "alternative" cuts.
2. Then type: soundboard > matrix > unknown > audience.
3. Then rating, but only counted when the recording has at least 3 reviews.
4. Then review count.

The type comes mainly from tokens in the archive.org identifier (`sbd`, `mtx`,
`aud`), because the free-text `source` field is messy and often empty. Shows
with few reviews have a weak ranking. Press `R` on a track list to try another
recording.

Year listings are cached in `~/.cache/deadputer` for 7 days so browsing is
fast. If you're offline, stale cache entries are used instead of failing.
Audio is never cached.

## Tested on

- **M5Stack CardputerZero:** installed from the .deb, launched from APPLaunch,
  and played shows with the keypad.
- **Clean arm64 Debian (bookworm and trixie containers):** the package
  installs with its dependencies, the app starts and runs headless without
  errors, the test suite passes, and `apt remove` leaves nothing behind.
- **macOS:** the desktop window, for development.

If something behaves differently on your hardware or OS, please open an issue.

## Known limits

- No search, favorites, or offline playback yet.
- Years are fixed to 1965–1995.
- Recordings archive.org files with a month but no day (e.g. `gd1970-07-00…`)
  appear under that month but are dated the 1st (`07-01`), which is
  a placeholder, not the real date. Recordings with no month or day at all
  (`gd1977-00-00…`: tuning tapes, interviews, radio spots) are left out.
- Recordings are streamed as the archive's MP3 derivatives (`VBR MP3`).
  Recordings without one show an empty track list.

## Contributing

Bug reports and pull requests are welcome. See
[CONTRIBUTING.md](CONTRIBUTING.md) for the dev setup, tests, project layout and
packaging details.

## Disclaimer and license

Deadputer is an unofficial hobby project. It is not affiliated with or endorsed
by the Grateful Dead, the Internet Archive or M5Stack. It stores no audio: it
streams recordings from the Internet Archive's Grateful Dead collection, under
whatever terms the Archive and its uploaders set. "Grateful Dead" is a
trademark of its owners.

The code is released under the [MIT License](LICENSE). See
[THIRD_PARTY.md](THIRD_PARTY.md) for the vendored packer script.
