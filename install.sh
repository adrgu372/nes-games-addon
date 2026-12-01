#!/bin/sh
# Install the addon and its helper scripts.
#
#   ./install.sh [--kodi-home DIR] [--prefix DIR] [--rom-dir DIR]
#
# Defaults match the tested Raspberry Pi kiosk, where Kodi runs as root from
# /root/.kodi and helper scripts live in /usr/local/bin.
set -eu

KODI_HOME=/root/.kodi
PREFIX=/usr/local/bin
ROM_DIR=/home/adi/roms/nes

while [ $# -gt 0 ]; do
  case $1 in
    --kodi-home) KODI_HOME=$2; shift 2 ;;
    --prefix)    PREFIX=$2;    shift 2 ;;
    --rom-dir)   ROM_DIR=$2;   shift 2 ;;
    -h|--help)
      sed -n '2,7p' "$0" | sed 's/^# \{0,1\}//'
      exit 0 ;;
    *)
      echo "install.sh: unknown option: $1" >&2
      exit 2 ;;
  esac
done

HERE=$(cd "$(dirname "$0")" && pwd)

if [ ! -d "$KODI_HOME" ]; then
  echo "install.sh: no Kodi home at $KODI_HOME (use --kodi-home)" >&2
  exit 1
fi

echo "addon      -> $KODI_HOME/addons/script.nes.games"
install -d "$KODI_HOME/addons"
rm -rf "$KODI_HOME/addons/script.nes.games"
cp -r "$HERE/script.nes.games" "$KODI_HOME/addons/"

# The repo may hold files with a restrictive umask (cp keeps it). Kodi must be
# able to read every file it loads, especially when it does not run as root.
chmod -R a+rX "$KODI_HOME/addons/script.nes.games"
chmod a+x "$KODI_HOME/addons/script.nes.games/default.py" 2>/dev/null || true

echo "launcher   -> $PREFIX/nes-launch"
echo "mapper     -> $PREFIX/nes-mapper"
install -d "$PREFIX"
install -m 755 "$HERE/bin/nes-launch" "$PREFIX/nes-launch"
install -m 755 "$HERE/bin/nes-mapper" "$PREFIX/nes-mapper"

PROFILE=$KODI_HOME/userdata/addon_data/script.nes.games
echo "profile    -> $PROFILE"
install -d "$PROFILE"

echo "rom folder -> $ROM_DIR"
install -d "$ROM_DIR"

echo
echo "Sanity checks:"
for bin in mednafen nestopia xdotool python3; do
  if command -v "$bin" >/dev/null 2>&1; then
    echo "  ok       $bin"
  else
    echo "  MISSING  $bin"
  fi
done

echo
echo "Done. Open 'Programe -> Jocuri NES' in Kodi."
echo "If the addon does not appear, restart Kodi so it rescans addons."
