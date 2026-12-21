"""Firmware updates through fwupd, the Linux firmware service.

Knurl never writes firmware itself. It asks fwupd, which downloads
vendor-signed firmware from the Linux Vendor Firmware Service (LVFS),
checks it and flashes it. When the vendor has published nothing there, the
check reports that and no Update button appears.
"""

import json
import re
import shutil

from gi.repository import Gio, GLib

FWUPDMGR = "fwupdmgr"


def available():
    return shutil.which(FWUPDMGR) is not None


def _key(text):
    return re.sub(r"[^a-z0-9]", "", (text or "").lower())


def match(devices, name, version):
    """The fwupd device for a Knurl device, or None when it is not certain.

    Only Logitech devices count. The firmware string must match exactly one
    device; failing that, the name must. Two devices alike are left alone, so
    an update can never go to the wrong one.
    """
    ours = [d for d in devices if d.get("Plugin", "").startswith("logitech")]
    if version:
        same = [d for d in ours if _key(d.get("Version")) == _key(version)]
        if len(same) == 1:
            return same[0]
        if same:
            return None
    same = [d for d in ours if _key(d.get("Name")) == _key(name)]
    return same[0] if len(same) == 1 else None


def parse_devices(text):
    try:
        return json.loads(text).get("Devices", [])
    except (ValueError, AttributeError):
        return []


def newest_release(text):
    """The newest upgrade fwupd offers, from `get-updates ID --json`, or None."""
    for device in parse_devices(text):
        releases = device.get("Releases") or []
        upgrades = [r for r in releases if "is-upgrade" in r.get("Flags", [])]
        if upgrades:
            return upgrades[0]  # fwupd lists the newest first
    return None


def _run(args, done):
    """Run fwupdmgr without blocking; done(returncode, stdout, stderr)."""
    try:
        proc = Gio.Subprocess.new([FWUPDMGR, *args],
                                  Gio.SubprocessFlags.STDOUT_PIPE | Gio.SubprocessFlags.STDERR_PIPE)
    except GLib.Error as error:
        done(-1, "", error.message)
        return

    def finished(p, result):
        try:
            _ok, out, err = p.communicate_utf8_finish(result)
        except GLib.Error as error:
            done(-1, "", error.message)
            return
        done(p.get_exit_status(), out or "", err or "")
    proc.communicate_utf8_async(None, None, finished)


def _last_line(text):
    lines = [line.strip() for line in (text or "").splitlines() if line.strip()]
    return lines[-1] if lines else "fwupd did not answer"


def check(name, version, done):
    """Look for a newer firmware for one device.

    done(result) receives a dict: state is "update", "current", "unknown" or
    "error", with device_id, installed, latest and message where known.
    """
    stale = []

    def after_refresh(code, _out, _err):
        # 0 downloaded, 2 already fresh. Otherwise (offline) the check runs on
        # the catalogue fwupd already has, and says so.
        if code not in (0, 2):
            stale.append(True)
        _run(["get-devices", "--json"], after_devices)

    def after_devices(code, out, err):
        device = match(parse_devices(out), name, version)
        if device is None:
            done({"state": "unknown", "message": "fwupd can't identify this device" if code == 0 else _last_line(err)})
            return
        installed = device.get("Version", "")
        if "updatable" not in device.get("Flags", []):
            done({"state": "unknown", "installed": installed,
                  "message": "fwupd cannot update this device"})
            return

        def after_updates(code2, out2, err2):
            if code2 not in (0, 2):
                done({"state": "error", "installed": installed, "message": _last_line(err2 or out2)})
                return
            release = newest_release(out2)
            if release:
                done({"state": "update", "device_id": device["DeviceId"], "installed": installed,
                      "latest": release.get("Version", ""), "message": release.get("Summary", "")})
            else:
                done({"state": "current", "device_id": device["DeviceId"], "installed": installed,
                      "stale": bool(stale)})
        _run(["get-updates", device["DeviceId"], "--json"], after_updates)

    _run(["refresh"], after_refresh)


def install(device_id, done):
    """Let fwupd download, verify and flash the newest firmware; done(ok, message)."""
    def finished(code, out, err):
        done(code == 0, _last_line(out if code == 0 else (err or out)))
    _run(["update", device_id, "--assume-yes", "--no-reboot-check", "--no-unreported-check",
          "--no-metadata-check", "--no-remote-check"], finished)
