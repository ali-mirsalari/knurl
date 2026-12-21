"""Talks to the agent over D-Bus."""

import json

from gi.repository import Gio, GLib

from . import BUS_NAME, INTERFACE, OBJECT_PATH


class Client:
    def __init__(self):
        self.bus = Gio.bus_get_sync(Gio.BusType.SESSION)

    def call(self, method, signature=None, *args, timeout=20000):
        params = GLib.Variant(signature, args) if signature else None
        reply = self.bus.call_sync(BUS_NAME, OBJECT_PATH, INTERFACE, method, params, None,
                                   Gio.DBusCallFlags.NONE, timeout, None)
        return reply.unpack()

    def state(self):
        # Short timeout: an agent that is shutting down still owns its name but no longer answers.
        return json.loads(self.call("GetState", timeout=3000)[0])

    def start_service(self, done, method="StartUnit"):
        """Ask systemd to start (or restart) the agent; `done(error or None)` runs afterwards."""
        def finished(bus, result):
            try:
                bus.call_finish(result)
                done(None)
            except GLib.Error as error:
                Gio.DBusError.strip_remote_error(error)
                done(error.message)
        self.bus.call("org.freedesktop.systemd1", "/org/freedesktop/systemd1", "org.freedesktop.systemd1.Manager",
                      method, GLib.Variant("(ss)", ("knurl.service", "replace")), None,
                      Gio.DBusCallFlags.NONE, 10000, None, finished)

    def set_config(self, config, done):
        """Save without blocking the window; `done(error or None)` runs afterwards."""
        def finished(bus, result):
            try:
                bus.call_finish(result)
                done(None)
            except GLib.Error as error:
                Gio.DBusError.strip_remote_error(error)
                done(error.message)
        self.bus.call(BUS_NAME, OBJECT_PATH, INTERFACE, "SetConfig", GLib.Variant("(s)", (json.dumps(config),)),
                      None, Gio.DBusCallFlags.NONE, 20000, None, finished)

    def on_changed(self, callback):
        self.bus.signal_subscribe(BUS_NAME, INTERFACE, "Changed", OBJECT_PATH, None,
                                  Gio.DBusSignalFlags.NONE, lambda *_: callback())
