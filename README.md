# Jocuri NES — Kodi addon with per-game emulator choice

A small Kodi script addon that lists NES ROMs from a folder and launches them
fullscreen, letting you pick **which emulator** runs each game.

It was written for a Raspberry Pi Zero 2 W running Kodi as a kiosk (no desktop
environment), where the two available emulators are good at different things:

* **mednafen** gives a true 16:9 fullscreen picture and needs no help, but
  refuses some unlicensed mappers outright.
* **nestopia** loads those mappers, but only fills about 73 % of a 1280x720
  screen and never asks for X input focus on its own.

The addon, plus a small launcher script, hides that difference behind a single
menu.

## Features

* Scans one or more ROM directories for `.nes`, `.fds`, `.unf`, `.unif`, `.zip`.
* Shows a per-game dialog: **Automat / Mednafen / Nestopia**.
* `Automat` follows the iNES mapper: 216 and 212 go to nestopia (mednafen
  cannot load them), everything else to mednafen.
* The choice is remembered per ROM and shown next to the game name.
* Frees the HDMI audio device from Kodi before launching and restores it after,
  because ALSA here is exclusive: a second opener gets `Resource busy`.

## How it works

```
Kodi  →  script.nes.games/default.py
             │  releases Kodi's audio device
             └→ /usr/local/bin/nes-launch --emulator=<auto|mednafen|nestopia> ROM
                    │
                    ├─ auto → /usr/local/bin/nes-mapper ROM   (reads the iNES
                    │           header, also inside .zip)
                    ├─ mednafen → exec mednafen -sound.device plughw:0,0 ROM
                    └─ nestopia → start it, wait for its window, resize/move it
                                  to cover the screen, give it X input focus
```

`nes-launch` exists because nestopia needs window surgery that a Python
`subprocess` call cannot do cleanly:

1. It opens at 878x696 with a GTK menu bar.
2. Its video surface is not ready immediately — resizing too early freezes the
   picture while emulation keeps running underneath, which looks like a crash.
   The launcher waits 10 s first.
3. Kodi's kiosk has no window manager, so nobody gives nestopia the X input
   focus; without an explicit `xdotool windowfocus` the keys keep going to Kodi.

## Why `nes-mapper` exists

The first version of the launcher computed the mapper with `od` on the raw
file. For a zipped ROM the first bytes are the ZIP magic `PK\003\004`, so every
archive was read as mapper 0 and sent to mednafen, which then exited **255**:

```
iNES mapper 212 is not supported!
```

`nes-mapper` opens the archive and reads the real iNES header inside. It prints
`-1` when there is no readable iNES image.

## Why the profile path goes through `xbmcvfs`

The first version built the state file like this:

```python
os.path.join(ADDON.getAddonInfo('profile'), 'emulators.json')
```

Kodi returns `special://profile/addon_data/script.nes.games/` here, which
`os.path.join` does not understand: the result stays **relative**, so the file
lands next to Kodi's working directory. On the test machine the runit service
starts Kodi from `/etc/sv/kodi`, so the choices were silently written to

```
/etc/sv/kodi/special:/profile/addon_data/script.nes.games/emulators.json
```

Nothing failed and nothing was logged — the picks just never came back.
`profile_dir()` now calls `xbmcvfs.translatePath()` and rejects any result that
is not an absolute path, so a future Kodi change degrades to "choices are not
remembered" instead of scattering files across the filesystem.

## Requirements

On the Kodi machine:

| Package | Why |
|---|---|
| `kodi` (v21 tested) | the addon host |
| `mednafen` | default emulator |
| `nestopia` | fallback for mappers 216 / 212 |
| `xdotool` | window sizing, moving and focusing for nestopia |
| `unclutter` (optional) | hides the arrow cursor nestopia leaves on screen |
| `python3` | runs `nes-mapper` |

`xbmc.python` 3.0.0 (Kodi 19+) is required by the addon manifest.

## Installation

```sh
# 1. the addon
install -d /storage/.kodi/addons            # or ~/.kodi/addons
cp -r script.nes.games /storage/.kodi/addons/

# 2. the launcher and the mapper helper
install -m 755 bin/nes-launch /usr/local/bin/nes-launch
install -m 755 bin/nes-mapper /usr/local/bin/nes-mapper

# 3. the profile folder, where per-game choices are stored
install -d /storage/.kodi/userdata/addon_data/script.nes.games

# 4. your ROMs
install -d /storage/roms/nes                # then copy the files in
```

Then open **Programe → Jocuri NES** in Kodi.

Kodi caches addon metadata at startup, so a changed `addon.xml` description
only shows up after restarting Kodi. `default.py` is read on each run.

## Configuration

Paths are constants at the top of `default.py` and must be edited for any
other machine:

```python
LAUNCHER = '/usr/local/bin/nes-launch'
MAPPER = '/usr/local/bin/nes-mapper'
ROM_DIRS = ['/home/adi/roms/nes', '/root/roms/nes']
```

The launcher also hardcodes `DISPLAY=:0` and `/root/.Xauthority` fallbacks, and
runs mednafen with `-sound.device plughw:0,0`. These match the tested setup; a
different user or sound card needs changes in `bin/nes-launch`.

### Default controls

| Key | NES |
|---|---|
| arrows | d-pad |
| `Z` | A |
| `X` | B |
| `Enter` | Start |
| `Tab` | Select |
| `Esc` | quit, back to Kodi |

`Z`/`X` are mednafen's own defaults. Nestopia maps quit to `Esc` here as well —
without that it has no exit hotkey that a keyboard-only kiosk can reach.

### Emulator state kept outside this repo

The launcher relies on two emulator config files that are **not** shipped here
(they contain machine-specific paths):

`~/.mednafen/mednafen.cfg`
```
sound 1
sound.device plughw:0,0
sound.driver default
video.driver opengl
video.fs 1
nes.stretch full
```

`~/.config/nestopia/nestopia.conf`
```ini
v_fullscreen = 0
v_aspect = 0
[SDL]
Hotkeys.Quit = Esc       ; actually SDL.Hotkeys.Quit in the [SDL] section
```

Note that mednafen **writes command-line overrides back into its config on
exit**. Testing with `mednafen -nes.stretch 0 game.nes` permanently changes
your setup.

## Tested on

| | |
|---|---|
| Hardware | Raspberry Pi Zero 2 W Rev 1.0 (aarch64) |
| OS | Void Linux, kernel 6.12.87_1 |
| Init | runit |
| Display | X.Org X Server 1.21.1.23, 1280x720, **no window manager** |
| Kodi | 21.2 (21.2.0) |
| mednafen | 1.32.1 |
| nestopia | 1.53.2 (UE) |
| xdotool | 4.20260303.1 |
| unclutter-xfixes | 1.6 |
| Python | 3.14.5 |
| Input | Bluetooth keyboard (Samsung Q3572) |

### Verified behaviour on that setup

| Check | Result |
|---|---|
| mednafen fullscreen | `Destination Rectangle: X=0, Y=0, W=1280, H=720` — 16:9, 100 % of screen |
| nestopia window | resized to 1280x744 then moved to `0,-24`, covering the display |
| nestopia picture area | 939x720 (about 73 %), 4:3 with side bars — a limit of nestopia, not of the addon |
| mapper detection | all seven test ROMs read correctly, including two zipped ones |
| `--emulator=` override | each of `auto`, `mednafen`, `nestopia` starts the expected binary |
| invalid arguments | unknown emulator or missing ROM → exit 2 with a message |
| per-game dialog | used to launch both emulators from the Kodi UI, e.g. `launching (nestopia)` then `launching (mednafen)` for the same game |
| profile path | in a running Kodi 21.2: `special://profile/addon_data/script.nes.games/` → `/root/.kodi/userdata/addon_data/script.nes.games/` |
| per-game memory | choices survive a Kodi restart and are read back from the JSON file |

## Known limitations

* nestopia cannot fill 16:9 without stretching. `v_aspect` only offers Auto,
  1:1, 4:3 and 5:4. Filling the screen would distort a 4:3 image by ~33 %.
* nestopia's own fullscreen mode renders a **white screen** here, because Mesa
  on the VC4 GPU only provides a legacy GL profile and nestopia falls back to
  `Renderer: Legacy OpenGL (Fallback)`. The launcher therefore keeps it
  windowed and resizes the window instead.
* Only NES mappers that the two emulators support can be played. `nes-mapper`
  reports the number but does not translate one mapper into another.
* The addon assumes a single X display at `:0` and a single ALSA device.
* Restarting the `kodi` runit service is **not** a clean way to reload the
  addon: `startx` ignores TERM and the service can end up stuck in `got TERM`.
  `default.py` is re-read on every run, so restarting Kodi is only needed after
  changing `addon.xml`.

## Licence

GPL-2.0-only. See [LICENSE](LICENSE).

This repository contains no ROMs and no emulator binaries. NES games are
copyrighted; supply your own legally obtained dumps.
