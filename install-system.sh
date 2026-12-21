#!/bin/sh
# Install the system parts of Knurl. Run once with sudo:
#
#   sudo ./install-system.sh               device access and the Bolt sleep fix
#   sudo ./install-system.sh --no-sleep-fix  device access only
#   sudo ./install-system.sh --uninstall   remove both
#
# Device access: a udev rule that lets the logged-in user talk to Logitech
# receivers and devices and create Knurl's virtual input device.
# Sleep fix: a systemd sleep hook that stops a Bolt keyboard from waking the
# computer right after it suspends (see data/50-knurl-bolt-wake).
set -eu
here=$(cd "$(dirname "$0")" && pwd)
rules=/etc/udev/rules.d/70-knurl.rules
hook=/usr/lib/systemd/system-sleep/50-knurl-bolt-wake
# An earlier hand-made copy of the same fix; replaced so it does not run twice.
older=/usr/lib/systemd/system-sleep/50-bolt-keyboard-wake

[ "$(id -u)" = 0 ] || { echo "Run it with sudo: sudo $0 $*" >&2; exit 1; }

reload() { udevadm control --reload && udevadm trigger --subsystem-match=hidraw --subsystem-match=misc; }

if [ "${1:-}" = --uninstall ]; then
    rm -f "$rules" "$hook"
    reload
    echo "Removed the device access rule and the sleep fix."
    exit 0
fi

install -m 644 "$here/data/70-knurl.rules" "$rules"
reload
echo "Device access: installed ($rules)."

if [ "${1:-}" = --no-sleep-fix ]; then
    rm -f "$hook"
    echo "Sleep fix: not installed."
    exit 0
fi
install -m 755 "$here/data/50-knurl-bolt-wake" "$hook"
if [ -f "$older" ] && grep -q "spurious suspend wake on the MX Keys S" "$older"; then
    rm -f "$older"
    echo "Sleep fix: replaced the older copy ($older)."
fi
echo "Sleep fix: installed ($hook). It only acts when a Logi Bolt receiver is plugged in."
