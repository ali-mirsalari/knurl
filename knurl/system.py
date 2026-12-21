"""Knurl's system parts: the device access rule and the Bolt keyboard sleep fix.

They live outside the home folder, so installing them needs the
administrator password. The window runs install-system.sh through pkexec,
which asks for it in the desktop's own dialog.
"""

import glob
import os
from pathlib import Path

from gi.repository import Gio, GLib

RULE = Path("/etc/udev/rules.d/70-knurl.rules")
HOOK = Path("/usr/lib/systemd/system-sleep/50-knurl-bolt-wake")
OLDER_HOOK = Path("/usr/lib/systemd/system-sleep/50-bolt-keyboard-wake")
SCRIPT = Path(__file__).resolve().parent.parent / "install-system.sh"


def bolt_receiver():
    for path in glob.glob("/sys/bus/usb/devices/*/idProduct"):
        try:
            if Path(path).read_text().strip() == "c548" and \
                    Path(path).with_name("idVendor").read_text().strip() == "046d":
                return True
        except OSError:
            continue
    return False


def logitech_access():
    """True when this user can already open a Logitech hidraw node (through any rule)."""
    for node in glob.glob("/sys/class/hidraw/hidraw*"):
        try:
            if ":0000046D:" in (Path(node) / "device" / "uevent").read_text().upper():
                return os.access(f"/dev/{os.path.basename(node)}", os.R_OK | os.W_OK)
        except OSError:
            continue
    return False


def status():
    """(device access text, sleep fix text, whether installing would add something)."""
    if RULE.exists():
        access, need_access = "Installed", False
    elif logitech_access():
        access, need_access = "Working through another rule on this computer", False
    else:
        access, need_access = "Not installed. Knurl can’t open your devices without it.", True
    if HOOK.exists():
        sleep, need_sleep = "Installed", False
    elif OLDER_HOOK.exists():
        sleep, need_sleep = "An older copy is active. Installing replaces it.", True
    elif bolt_receiver():
        sleep, need_sleep = "Not installed", True
    else:
        sleep, need_sleep = "Not needed: no Bolt receiver is plugged in", False
    return access, sleep, need_access or need_sleep


def install(done):
    """Run install-system.sh as administrator; done(ok, message)."""
    if not SCRIPT.exists():
        done(False, "install-system.sh is missing. Reinstall Knurl.")
        return
    try:
        proc = Gio.Subprocess.new(["pkexec", str(SCRIPT)],
                                  Gio.SubprocessFlags.STDOUT_PIPE | Gio.SubprocessFlags.STDERR_MERGE)
    except GLib.Error as error:
        done(False, error.message)
        return

    def finished(p, result):
        try:
            _ok, out, _err = p.communicate_utf8_finish(result)
        except GLib.Error as error:
            done(False, error.message)
            return
        code = p.get_exit_status()
        if code in (126, 127):  # pkexec: dialog dismissed or not authorised
            done(False, "Not installed: the password was not given")
        else:
            lines = [line for line in (out or "").splitlines() if line.strip()]
            done(code == 0, lines[-1] if lines else "")
    proc.communicate_utf8_async(None, None, finished)
