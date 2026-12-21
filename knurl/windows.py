"""Reports the class of the focused window, for application profiles."""

import json
import logging
import os
import re
import shutil
import socket
import subprocess
import threading
from pathlib import Path

from gi.repository import Gio, GLib

from . import BUS_NAME, INTERFACE, OBJECT_PATH

log = logging.getLogger(__name__)
KWIN_NAME = "knurl-window-watcher"
KWIN_SCRIPT = f"""
function report(window) {{
    callDBus("{BUS_NAME}", "{OBJECT_PATH}", "{INTERFACE}", "ReportWindow",
             window ? String(window.resourceClass) : "");
}}
workspace.windowActivated.connect(report);
report(workspace.activeWindow);
"""


class KWin:
    """Plasma, on Wayland or X11: a small KWin script calls us back over D-Bus."""

    def __init__(self, bus):
        self.bus = bus

    def _call(self, path, iface, method, args=None):
        return self.bus.call_sync("org.kde.KWin", path, iface, method, args, None,
                                  Gio.DBusCallFlags.NONE, 3000, None)

    def start(self):
        script = Path(GLib.get_user_runtime_dir()) / "knurl-window-watcher.js"
        script.write_text(KWIN_SCRIPT)
        self.stop()
        number = self._call("/Scripting", "org.kde.kwin.Scripting", "loadScript",
                            GLib.Variant("(ss)", (str(script), KWIN_NAME))).unpack()[0]
        self._call(f"/Scripting/Script{number}", "org.kde.kwin.Script", "run")

    def stop(self):
        try:
            self._call("/Scripting", "org.kde.kwin.Scripting", "unloadScript", GLib.Variant("(s)", (KWIN_NAME,)))
        except GLib.Error:
            pass


class Follow:
    """Desktops that stream focus changes as lines, from a command or a socket."""

    def __init__(self, report, open_stream, parse):
        self.report, self.open_stream, self.parse = report, open_stream, parse
        self.process = None

    def start(self):
        threading.Thread(target=self._run, daemon=True).start()

    def _run(self):
        try:
            for line in self.open_stream(self):
                app = self.parse(line)
                if app is not None:
                    self.report(app)
        except OSError as error:
            log.warning("Window tracking stopped: %s", error)

    def stop(self):
        if self.process:
            self.process.terminate()


def _command(*argv):
    def stream(watcher):
        watcher.process = subprocess.Popen(argv, stdout=subprocess.PIPE, text=True)
        return watcher.process.stdout
    return stream


def _hyprland(_watcher):
    sock = socket.socket(socket.AF_UNIX)
    sock.connect(f"{GLib.get_user_runtime_dir()}/hypr/{os.environ['HYPRLAND_INSTANCE_SIGNATURE']}/.socket2.sock")
    return sock.makefile(encoding="utf-8", errors="replace")


def parse_hyprland(line):
    return line[14:].split(",")[0].strip() if line.startswith("activewindow>>") else None


def parse_sway(line):
    event = json.loads(line)
    if event.get("change") != "focus":
        return None
    box = event.get("container", {})
    return box.get("app_id") or (box.get("window_properties") or {}).get("class") or ""


def parse_x11(line):
    window = re.search(r"0x[0-9a-f]+", line)
    if not window:
        return None
    out = subprocess.run(["xprop", "-id", window[0], "WM_CLASS"], capture_output=True, text=True).stdout
    names = re.findall(r'"([^"]*)"', out)
    return names[-1] if names else ""


def create(bus, report):
    """Pick a watcher for this desktop, or None if it offers no way to ask."""
    desktop = os.environ.get("XDG_CURRENT_DESKTOP", "").upper()
    if "KDE" in desktop:
        return KWin(bus)
    if os.environ.get("HYPRLAND_INSTANCE_SIGNATURE"):
        return Follow(report, _hyprland, parse_hyprland)
    if os.environ.get("SWAYSOCK"):
        return Follow(report, _command("swaymsg", "-t", "subscribe", "-m", '["window"]'), parse_sway)
    if os.environ.get("XDG_SESSION_TYPE") == "x11" and shutil.which("xprop"):
        return Follow(report, _command("xprop", "-root", "-spy", "_NET_ACTIVE_WINDOW"), parse_x11)
    return None
