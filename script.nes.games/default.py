# -*- coding: utf-8 -*-
import json
import os
import subprocess
import sys

import xbmc
import xbmcgui
import xbmcaddon
import xbmcvfs

ADDON = xbmcaddon.Addon()
ADDON_NAME = 'Jocuri NES'
SCRIPT_ID = 'script.nes.games'

LAUNCHER = '/usr/local/bin/nes-launch'
MAPPER = '/usr/local/bin/nes-mapper'
ROM_DIRS = ['/home/adi/roms/nes', '/root/roms/nes']
EXTS = ('.nes', '.fds', '.unf', '.unif', '.zip')
SIZE = 5 * 1024 * 1024 * 1024

# (id passed to nes-launch, label shown in the dialog)
EMULATORS = (
    ('auto', 'Automat (dupa mapper)'),
    ('mednafen', 'Mednafen'),
    ('nestopia', 'Nestopia'),
)

CONTROLS = ('Emulator:[CR]'
            '  La fiecare joc alegi cu ce emulator porneste.[CR]'
            '  "Automat" urmeaza mapperul: 216 si 212 merg pe Nestopia[CR]'
            '  (mednafen nu le poate incarca), restul pe Mednafen.[CR]'
            '  Alegerea se tine minte pentru fiecare joc.[CR][CR]'
            'In joc (tastatura Bluetooth):[CR]'
            '  Sageti      - directii[CR]'
            '  Z           - buton A[CR]'
            '  X           - buton B[CR]'
            '  Enter       - Start[CR]'
            '  Tab         - Select[CR]'
            '  Esc         - iesi din joc, revii in Kodi[CR][CR]'
            '  Mednafen:[CR]'
            '    F5 / F7   - salveaza / incarca savestate[CR]'
            '    F10       - reset[CR]'
            '    F9        - meniu ajutor[CR]'
            '    Alt+Enter - fullscreen on/off[CR][CR]'
            'Jocurile se pun in folderul:[CR]'
            '  /home/adi/roms/nes')


def log(msg):
    xbmc.log('[%s] %s' % (SCRIPT_ID, msg), xbmc.LOGINFO)


def pretty_name(path):
    name = os.path.basename(path)
    base, _ = os.path.splitext(name)
    return base.strip() or name


def scan_roms():
    games = []
    for d in ROM_DIRS:
        if not os.path.isdir(d):
            continue
        for root, dirs, files in os.walk(d):
            dirs[:] = sorted(x for x in dirs if not x.startswith('.'))
            for fn in files:
                if fn.startswith('.') or not fn.lower().endswith(EXTS):
                    continue
                full = os.path.join(root, fn)
                try:
                    if os.path.getsize(full) > SIZE:
                        continue
                except OSError:
                    continue
                games.append(full)
    games.sort(key=lambda p: (os.path.basename(p).lower(), p.lower()))
    return games


def auto_emulator(path):
    """What nes-launch would pick on its own, for the dialog label."""
    try:
        out = subprocess.check_output(
            [MAPPER, path], stderr=subprocess.DEVNULL).decode().strip()
    except Exception as exc:
        log('mapper lookup failed for %s: %s' % (path, exc))
        out = '-1'
    return 'nestopia' if out in ('216', '212') else 'mednafen'


def profile_dir():
    """Return the addon profile folder as a real filesystem path.

    Kodi hands out a special:// URL here,
    e.g. "special:/profile/addon_data/script.nes.games/". os.path.join does not
    understand it, so the result is *relative* and the file lands next to
    Kodi's working directory instead of in userdata. On the test machine that
    silently created /etc/sv/kodi/special:/profile/addon_data/... because the
    kodi runit service starts Kodi from /etc/sv/kodi.

    xbmcvfs.translatePath is the supported way to resolve it. Anything still
    not absolute is rejected, so a future Kodi change degrades to "choices are
    not remembered" instead of scattering files around the filesystem.
    """
    raw = ADDON.getAddonInfo('profile')
    try:
        path = xbmcvfs.translatePath(raw)
    except Exception as exc:
        log('could not translate profile path %r: %s' % (raw, exc))
        path = raw
    if not os.path.isabs(path):
        log('profile path is not absolute (%r -> %r); '
            'per-game choices disabled' % (raw, path))
        return ''
    return path


def choice_file():
    base = profile_dir()
    if not base:
        return ''
    return os.path.join(base, 'emulators.json')


def load_choices():
    target = choice_file()
    if not target:
        return {}
    try:
        with open(target, 'r') as handle:
            data = json.load(handle)
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def save_choice(path, emulator):
    """Remember the pick per ROM. 'auto' is the default, so it is not stored."""
    target = choice_file()
    if not target:
        return
    choices = load_choices()
    if emulator == 'auto':
        if path not in choices:
            return
        choices.pop(path, None)
    else:
        if choices.get(path) == emulator:
            return
        choices[path] = emulator
    try:
        os.makedirs(os.path.dirname(target), exist_ok=True)
        with open(target, 'w') as handle:
            json.dump(choices, handle, indent=1, sort_keys=True)
    except Exception as exc:
        log('could not save emulator choice: %s' % exc)


def ask_emulator(path):
    """Return an emulator id, or None when the user cancels."""
    ids = [key for key, _ in EMULATORS]
    stored = load_choices().get(path, 'auto')
    try:
        preselect = ids.index(stored)
    except ValueError:
        preselect = 0

    labels = []
    for key, label in EMULATORS:
        if key == 'auto':
            label = '%s  -  acum: %s' % (label, auto_emulator(path))
        labels.append(label)
    labels.append('[ Anuleaza ]')

    idx = xbmcgui.Dialog().select(
        'Emulator pentru: %s' % pretty_name(path),
        labels, preselect=preselect)
    if idx < 0 or idx >= len(EMULATORS):
        return None

    emulator = EMULATORS[idx][0]
    save_choice(path, emulator)
    return emulator


AUDIO_SETTING = 'audiooutput.audiodevice'
AUDIO_SILENT = 'ALSA:silent|Null output'


def _rpc(method, params=None):
    req = {'jsonrpc': '2.0', 'method': method, 'id': 1}
    if params:
        req['params'] = params
    try:
        return json.loads(xbmc.executeJSONRPC(json.dumps(req)))
    except Exception as exc:
        log('rpc %s failed: %s' % (method, exc))
        return {}


def snd_busy():
    me = str(os.getpid())
    try:
        pids = os.listdir('/proc')
    except OSError:
        return False
    for pid in pids:
        if not pid.isdigit() or pid == me:
            continue
        fddir = '/proc/%s/fd' % pid
        try:
            fds = os.listdir(fddir)
        except OSError:
            continue
        for fd in fds:
            try:
                target = os.readlink(os.path.join(fddir, fd))
            except OSError:
                continue
            if target.startswith('/dev/snd/pcm'):
                return True
    return False


def release_audio():
    cur = _rpc('Settings.GetSettingValue', {'setting': AUDIO_SETTING})
    current = cur.get('result', {}).get('value')
    if not current or current == AUDIO_SILENT:
        return current
    log('releasing audio, Kodi device was: %s' % current)
    _rpc('Settings.SetSettingValue',
         {'setting': AUDIO_SETTING, 'value': AUDIO_SILENT})
    for _ in range(20):
        if not snd_busy():
            log('HDMI is free')
            break
        xbmc.sleep(250)
    else:
        log('warning: HDMI still busy after waiting')
    return current


def restore_audio(previous):
    if previous and previous != AUDIO_SILENT:
        log('restoring audio device: %s' % previous)
        _rpc('Settings.SetSettingValue',
             {'setting': AUDIO_SETTING, 'value': previous})


def play(path, emulator='auto'):
    if not os.path.exists(LAUNCHER):
        xbmcgui.Dialog().ok(ADDON_NAME, 'Nu gasesc lansatorul:[CR]%s' % LAUNCHER)
        return

    try:
        if xbmc.Player().isPlaying():
            xbmc.Player().stop()
    except Exception:
        pass

    env = dict(os.environ)
    env['HOME'] = '/root'
    env['USER'] = 'root'
    env['DISPLAY'] = ':0'
    env['XDG_RUNTIME_DIR'] = '/tmp/runtime-root'
    try:
        os.makedirs('/tmp/runtime-root', exist_ok=True)
    except Exception:
        pass

    previous = release_audio()
    code = None
    try:
        log('launching (%s): %s' % (emulator, path))
        proc = subprocess.Popen(
            [LAUNCHER, '--emulator=%s' % emulator, path],
            env=env, cwd='/root',
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            start_new_session=True)
        code = proc.wait()
        log('emulator exit code %s' % code)
    finally:
        restore_audio(previous)

    if code not in (0, 1, 15, -15):
        xbmcgui.Dialog().ok(ADDON_NAME,
                            'Emulatorul s-a inchis cu codul %s.' % code)
    return code


def show_controls():
    xbmcgui.Dialog().textviewer(ADDON_NAME + ' - controale', CONTROLS)


def parse_argv():
    """Support 'play=<rom>' plus an optional 'emulator=<id>' from the CLI."""
    path = None
    emulator = 'auto'
    for arg in sys.argv[1:]:
        if arg.startswith('play='):
            path = arg[5:]
        elif arg.startswith('emulator='):
            emulator = arg[9:]
    return path, emulator


def main():
    log('started')
    cli_path, cli_emulator = parse_argv()
    if cli_path:
        play(cli_path, cli_emulator)
        return

    choices = load_choices()
    while True:
        games = scan_roms()
        if not games:
            xbmcgui.Dialog().ok(
                ADDON_NAME,
                'Nu am gasit niciun joc.[CR][CR]'
                'Pune fisiere .nes in:[CR]'
                '/home/adi/roms/nes[CR][CR]'
                'Apoi deschide din nou acest addon.')
            return

        labels = []
        for path in games:
            name = pretty_name(path)
            sub = os.path.basename(os.path.dirname(path))
            label = name if sub in ('nes', 'roms') else '%s  [%s]' % (name, sub)
            picked = choices.get(path)
            if picked:
                label = '%s  (%s)' % (label, picked)
            labels.append(label)
        labels.append('[ Info / Controale ]')

        idx = xbmcgui.Dialog().select(
            '%s  (%d jocuri)' % (ADDON_NAME, len(games)), labels,
            useDetails=False)
        if idx < 0:
            return
        if idx == len(games):
            show_controls()
            continue

        path = games[idx]
        emulator = ask_emulator(path)
        if emulator is None:
            continue
        play(path, emulator)
        choices = load_choices()


if __name__ == '__main__':
    try:
        main()
    except Exception as exc:
        log('FATAL: %s' % exc)
        xbmcgui.Dialog().ok(ADDON_NAME, 'Eroare: %s' % str(exc))
