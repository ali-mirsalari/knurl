#!/bin/sh
# Install Knurl for the current user. `./install.sh --uninstall` removes it.
set -eu
here=$(cd "$(dirname "$0")" && pwd)
data=${XDG_DATA_HOME:-$HOME/.local/share}
units=${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user
bin=$HOME/.local/bin/knurl
app=com.alimirsalari.knurl

# Files installed under the earlier ID, local.knurl.
remove_old_id() {
    rm -f "$data/dbus-1/services/local.knurl.Agent.service" "$data/applications/local.knurl.App.desktop" \
        "$data/icons/hicolor/scalable/apps/local.knurl.App.svg"
}

if [ "${1:-}" = --uninstall ]; then
    systemctl --user disable --now knurl.service 2>/dev/null || true
    rm -rf "$data/knurl"
    rm -f "$bin" "$units/knurl.service" "$data/dbus-1/services/$app.agent.service" \
        "$data/applications/$app.desktop" "$data/icons/hicolor/scalable/apps/$app.svg"
    remove_old_id
    systemctl --user daemon-reload
    echo "Removed. Your settings are still in ~/.config/knurl."
    exit 0
fi

python3 -c 'import evdev, yaml, gi; gi.require_version("Adw", "1"); from gi.repository import Adw' ||
    { echo "Missing packages. On Arch: python-evdev python-gobject python-yaml libadwaita" >&2; exit 1; }
# Close an open Knurl window so it does not keep running the old code; it is reopened at the end.
window_open=false
has_window() {
    gdbus call --session -d org.freedesktop.DBus -o /org/freedesktop/DBus \
        -m org.freedesktop.DBus.NameHasOwner "$1" 2>/dev/null | grep -q true
}
# local.knurl.App is the ID used before com.alimirsalari.knurl.
for id in "$app" local.knurl.App; do
    has_window "$id" || continue
    window_open=true
    gdbus call --session -d "$id" -o "/$(echo "$id" | tr . /)" -m org.gtk.Actions.Activate quit '[]' '{}' \
        >/dev/null 2>&1 || true
    for _ in 1 2 3 4 5 6 7 8 9 10; do
        has_window "$id" || break
        sleep 0.5
    done
done
rm -rf "$data/knurl"
mkdir -p "$data/knurl/knurl" "$(dirname "$bin")"
cp "$here"/knurl/*.py "$data/knurl/knurl/"
cp -r "$here"/knurl/art "$data/knurl/knurl/"
# The window offers to install the system parts with this script (through pkexec).
mkdir -p "$data/knurl/data"
cp "$here/install-system.sh" "$data/knurl/"
cp "$here/data/70-knurl.rules" "$here/data/50-knurl-bolt-wake" "$data/knurl/data/"
printf '#!/bin/sh\nPYTHONPATH="%s" exec /usr/bin/python3 -m knurl "$@"\n' "$data/knurl" > "$bin"
chmod 755 "$bin"
put() { mkdir -p "$(dirname "$2")"; sed "s|@BIN@|$bin|g" "$here/data/$1" > "$2"; }
put knurl.service "$units/knurl.service"
put $app.agent.service "$data/dbus-1/services/$app.agent.service"
put $app.desktop "$data/applications/$app.desktop"
put $app.svg "$data/icons/hicolor/scalable/apps/$app.svg"
remove_old_id
systemctl --user daemon-reload
# Start at login: the background service and its tray icon, never the window.
systemctl --user enable --quiet knurl.service
# Start the background service with the new code, also when it was stopped.
systemctl --user restart knurl.service
if $window_open; then
    # Run it under the user's session manager, detached from this terminal.
    systemd-run --user --quiet --collect "$bin" >/dev/null 2>&1 || true
    echo "Installed, and reopened the Knurl window."
else
    echo "Installed. Open Knurl from your app menu, or run: knurl"
fi
echo "Knurl starts at login in the system tray. Its window opens only when you click the tray icon or open Knurl."
if [ ! -f /etc/udev/rules.d/70-knurl.rules ] ||
    { [ ! -f /usr/lib/systemd/system-sleep/50-knurl-bolt-wake ] && grep -qsx 'c548' /sys/bus/usb/devices/*/idProduct; }; then
    echo "Once, for device access and the Bolt keyboard sleep fix: sudo $here/install-system.sh"
fi
