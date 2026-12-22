"""Background service: runs the engine and answers the window over D-Bus."""

import copy
import json
import logging
import signal

import gi

gi.require_version("Gtk", "4.0")
from gi.repository import Gio, GLib, Gtk  # noqa: E402

from . import APP_ID, BUS_NAME, INTERFACE, OBJECT_PATH, config, windows  # noqa: E402
from .actions import Output, Runner  # noqa: E402
from .engine import Engine, desktop_scroll_factor  # noqa: E402

log = logging.getLogger(__name__)

XML = f"""<node><interface name="{INTERFACE}">
<method name="GetState"><arg type="s" direction="out"/></method>
<method name="SetConfig"><arg type="s" direction="in"/></method>
<method name="SwitchHost"><arg type="s" direction="in"/><arg type="i" direction="in"/></method>
<method name="Refresh"/>
<method name="ShowRing"/>
<method name="ReportWindow"><arg type="s" direction="in"/></method>
<signal name="Changed"/>
</interface></node>"""


class Agent:
    def __init__(self):
        self.loop = GLib.MainLoop()
        self.bus = Gio.bus_get_sync(Gio.BusType.SESSION)
        self.watcher = self.ring = self.engine = self.tray = None
        self._changed_pending = False
        self.exit_code = 0

    def run(self):
        Gio.bus_own_name_on_connection(self.bus, BUS_NAME, Gio.BusNameOwnerFlags.DO_NOT_QUEUE,
                                       self._start, self._name_lost)
        for sig in (signal.SIGINT, signal.SIGTERM):
            GLib.unix_signal_add(GLib.PRIORITY_HIGH, sig, self.loop.quit)
        self.loop.run()
        if self.watcher:
            self.watcher.stop()
        if self.tray:
            self.tray.stop()
        if self.engine:
            self.engine.stop()
        return self.exit_code

    def quit(self):
        """Close the window if it is open, hand the devices back and stop.

        The agent exits cleanly, so systemd leaves it stopped; opening Knurl
        or logging in again starts it.
        """
        self.bus.call(APP_ID, "/" + APP_ID.replace(".", "/"), "org.gtk.Actions", "Activate",
                      GLib.Variant("(sava{sv})", ("quit", [], {})), None,
                      Gio.DBusCallFlags.NO_AUTO_START, 1000, None,
                      lambda bus, result: (self._finish_quiet(bus, result), self.loop.quit()))

    @staticmethod
    def _finish_quiet(bus, result):
        try:
            bus.call_finish(result)
        except GLib.Error:
            pass  # no window open

    def _name_lost(self, *_args):
        log.error("Another Knurl agent is already running")
        self.exit_code = 1
        self.loop.quit()

    def _start(self, *_args):
        try:
            self.output = Output()
            runner = Runner(self.output, self._desktop, lambda: GLib.idle_add(self._show_ring),
                            lambda: self.engine.config["sequences"])
            self.engine = Engine(config.default_path(), runner, self._changed, self._low_battery,
                                 scroll_factor=desktop_scroll_factor())
        except (OSError, config.ConfigError) as error:
            log.error("Cannot start: %s", error)
            self.exit_code = 1
            return self.loop.quit()
        if Gtk.init_check():
            from .ring import Ring
            self.ring = Ring(lambda action: self.engine.submit(self._from_ring, action))
        self.bus.register_object(OBJECT_PATH, Gio.DBusNodeInfo.new_for_xml(XML).interfaces[0], self._call)
        self.engine.start()
        from .tray import Tray
        self.tray = Tray(self.bus, self._tray_action)
        try:
            self.tray.start()
            self.tray.update(self.engine.snapshot())
        except GLib.Error as error:
            log.warning("No tray icon: %s", error.message)
            self.tray = None
        self.watcher = windows.create(self.bus, self._window)
        if self.watcher:
            try:
                self.watcher.start()
            except GLib.Error as error:
                log.warning("Application profiles are unavailable: %s", error.message)

    def _from_ring(self, action):
        mouse = next((s.device for s in self.engine.sessions.values() if s.device.info["kind"] != "keyboard"), None)
        self.engine.runner.tap(action, mouse)

    def _show_ring(self):
        if self.ring:
            self.ring.toggle(self.engine.config["ring"], self.engine.config["sequences"])
        return False

    def _window(self, app):
        if not app.lower().startswith((APP_ID.lower(), "knurl")):
            self.engine.submit(self.engine.set_app, app)

    def _desktop(self, shortcut):
        """Ask KWin to act directly, whatever keys the user bound to it."""
        if not isinstance(self.watcher, windows.KWin):
            return False
        try:
            self.bus.call_sync("org.kde.kglobalaccel", "/component/kwin", "org.kde.kglobalaccel.Component",
                               "invokeShortcut", GLib.Variant("(s)", (shortcut,)), None,
                               Gio.DBusCallFlags.NONE, 1000, None)
            return True
        except GLib.Error as error:
            log.warning("KWin shortcut %r failed: %s", shortcut, error.message)
            return False

    def _changed(self):
        if not self._changed_pending:
            self._changed_pending = True
            GLib.timeout_add(60, self._emit_changed)

    def _tray_action(self, action):
        """Menu choices from the tray: turn Knurl on or off, or quit."""
        if action == "quit":
            return self.quit()

        def work():
            data = copy.deepcopy(self.engine.config)
            if action == "toggle":
                data["enabled"] = not data.get("enabled", True)
            elif action == "show":
                data["tray"] = True
            else:
                return
            self.engine.replace_config(data)
        self.engine.submit(work)

    def _emit_changed(self):
        self._changed_pending = False
        self.bus.emit_signal(None, OBJECT_PATH, INTERFACE, "Changed", None)
        if self.tray:
            self.tray.update(self.engine.snapshot())
        return False

    def _low_battery(self, name, percent):
        GLib.idle_add(lambda: self.bus.call(
            "org.freedesktop.Notifications", "/org/freedesktop/Notifications", "org.freedesktop.Notifications",
            "Notify", GLib.Variant("(susssasa{sv}i)", ("Knurl", 0, "battery-caution", f"{name} battery is low",
                                                       f"{percent}% left. Charge it soon.", [], {}, -1)),
            None, Gio.DBusCallFlags.NONE, 2000, None, None) and False)

    def _call(self, _bus, _sender, _path, _iface, method, args, invocation):
        args = args.unpack()
        if method == "GetState":
            return invocation.return_value(GLib.Variant("(s)", (json.dumps(self.engine.snapshot()),)))
        if method in ("ShowRing", "ReportWindow"):
            self._show_ring() if method == "ShowRing" else self._window(*args)
            return invocation.return_value(None)

        def work():
            try:
                if method == "SetConfig":
                    self.engine.replace_config(json.loads(args[0]))
                elif method == "SwitchHost":
                    self.engine.switch_host(*args)
                else:
                    self.engine.refresh()
            except Exception as error:  # reported to the window, which shows it
                GLib.idle_add(lambda e=error: invocation.return_dbus_error(f"{INTERFACE}.Error", str(e)) and False)
            else:
                GLib.idle_add(lambda: invocation.return_value(None) and False)
        self.engine.submit(work)
