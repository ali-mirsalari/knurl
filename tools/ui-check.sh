#!/bin/bash
# Opens the Knurl window against a simulated agent in a private, headless KWin session,
# runs the window checks and saves screenshots. It never touches your real agent, devices or settings.
#
#   tools/ui-check.sh [output-folder]
#
# Prints "ok"/"FAIL" lines; screenshots go to the output folder (a new temporary one by default).
# Needs: kwin_wayland, dbus-run-session, GTK 4 and libadwaita (the same as the app).
set -u
here=$(cd "$(dirname "$0")" && pwd)
out=${1:-$(mktemp -d -t knurl-ui-XXXXXX)}
mkdir -p "$out"
work=$(mktemp -d -t knurl-session-XXXXXX)
mkdir -p "$work/rt" "$work/cfg"
chmod 700 "$work/rt"
timeout -k 2 110 dbus-run-session -- bash -c '
  export XDG_CONFIG_HOME="$1/cfg" XDG_RUNTIME_DIR="$1/rt" WAYLAND_DISPLAY=knurl-ui GDK_BACKEND=wayland
  unset DISPLAY
  timeout -k 2 90 kwin_wayland --virtual --width 1500 --height 1000 --socket knurl-ui --no-lockscreen >"$1/kwin.log" 2>&1 &
  kwin=$!
  sleep 3
  timeout -k 2 60 python3 -X faulthandler "$2/ui_check.py" "$3" >"$1/ui.log" 2>&1
  echo "exit $?" >>"$1/ui.log"
  kill $kwin 2>/dev/null
' _ "$work" "$here" "$out" </dev/null >/dev/null 2>&1
# Read the log only after the session is gone: helpers it started can hold a pipe open.
grep -E "^(ok|FAIL)|Traceback|Error|^exit" "$work/ui.log" | grep -v a11y
# Show where any Python error happened, not just that it did.
grep -A14 "^Traceback" "$work/ui.log" | grep -vE "^Traceback" | head -30
echo "screenshots: $out"
rm -rf "$work"
