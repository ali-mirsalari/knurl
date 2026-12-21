"""A system tray indicator for device batteries (StatusNotifierItem, as KDE Plasma and others show it).

The kernel does not report batteries of devices on a Bolt receiver, so the desktop's own battery
panel cannot list them. This puts them beside it: the icon is the device with the lowest battery,
filled to its level, and the tooltip lists every device. Clicking it opens Knurl.
"""

import logging
import os
import time
from pathlib import Path

from gi.repository import Gio, GLib

from . import APP_ID

log = logging.getLogger(__name__)

WATCHER = "org.kde.StatusNotifierWatcher"
PATH = "/StatusNotifierItem"
XML = """<node><interface name="org.kde.StatusNotifierItem">
<property name="Category" type="s" access="read"/><property name="Id" type="s" access="read"/>
<property name="Title" type="s" access="read"/><property name="Status" type="s" access="read"/>
<property name="WindowId" type="i" access="read"/><property name="IconName" type="s" access="read"/>
<property name="IconThemePath" type="s" access="read"/><property name="IconPixmap" type="a(iiay)" access="read"/>
<property name="OverlayIconName" type="s" access="read"/><property name="AttentionIconName" type="s" access="read"/>
<property name="ToolTip" type="(sa(iiay)ss)" access="read"/><property name="ItemIsMenu" type="b" access="read"/>
<property name="Menu" type="o" access="read"/>
<method name="Activate"><arg type="i" direction="in"/><arg type="i" direction="in"/></method>
<method name="SecondaryActivate"><arg type="i" direction="in"/><arg type="i" direction="in"/></method>
<method name="ContextMenu"><arg type="i" direction="in"/><arg type="i" direction="in"/></method>
<method name="ProvideXdgActivationToken"><arg type="s" direction="in"/></method>
<method name="Scroll"><arg type="i" direction="in"/><arg type="s" direction="in"/></method>
<signal name="NewIcon"/><signal name="NewToolTip"/><signal name="NewStatus"><arg type="s"/></signal>
</interface></node>"""

# Symbolic icons that follow the panel's text colour (Plasma's ColorScheme classes; others see currentColor).
STYLE = ('<style id="current-color-scheme">.ColorScheme-Text{color:#232629}'
         '.ColorScheme-NegativeText{color:#da4453}</style>')


def icon_svg(kind, level, low):
    """A mouse (or keyboard) outline, filled from the bottom (or left) to the battery level."""
    fill = "ColorScheme-NegativeText" if low else "ColorScheme-Text"
    level = max(0.0, min(1.0, level / 100))
    if kind == "keyboard":
        width = 15 * level
        body = ('<rect x="2.75" y="5.75" width="16.5" height="10.5" rx="2.5" fill="none" stroke="currentColor" '
                'stroke-width="1.5" class="ColorScheme-Text"/>'
                f'<rect x="3.5" y="6.5" width="{width:.2f}" height="9" rx="1.75" fill="currentColor" class="{fill}"/>')
    else:
        height = 15 * level
        body = ('<defs><mask id="m"><rect width="22" height="22" fill="#fff"/>'
                '<rect x="10.25" y="4.5" width="1.5" height="4" rx="0.75" fill="#000"/></mask></defs>'
                '<rect x="6.75" y="2.75" width="8.5" height="16.5" rx="4.25" fill="none" stroke="currentColor" '
                'stroke-width="1.5" class="ColorScheme-Text"/>'
                '<rect x="10.25" y="4.5" width="1.5" height="4" rx="0.75" fill="currentColor" class="ColorScheme-Text"/>'
                f'<rect x="7.5" y="{18.5 - height:.2f}" width="7" height="{height:.2f}" rx="3.5" fill="currentColor" '
                f'class="{fill}" mask="url(#m)"/>')
    return f'<svg xmlns="http://www.w3.org/2000/svg" width="22" height="22" viewBox="0 0 22 22">{STYLE}{body}</svg>'


def icon_theme():
    base = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "knurl" / "icons"
    folder = base / "hicolor" / "scalable" / "status"
    folder.mkdir(parents=True, exist_ok=True)
    return base, folder


class Tray:
    def __init__(self, bus, on_action=None):
        from .traymenu import TrayMenu
        self.bus, self.registered_id, self.owner_id = bus, 0, 0
        self.on_action = on_action
        self.token = ("", 0.0)  # the panel's latest activation token, and when it came
        self.menu = TrayMenu(bus, self._action)
        self.name = f"org.kde.StatusNotifierItem-{os.getpid()}-1"
        self.status, self.icon, self.tooltip = "Passive", "input-mouse", ("", "")
        self.base, self.folder = icon_theme()

    def start(self):
        info = Gio.DBusNodeInfo.new_for_xml(XML).interfaces[0]
        self.registered_id = self.bus.register_object(PATH, info, self._call, self._get, None)
        self.menu.start()
        self.owner_id = Gio.bus_own_name_on_connection(self.bus, self.name, Gio.BusNameOwnerFlags.NONE, None, None)
        # Register now, and again whenever the panel restarts.
        Gio.bus_watch_name_on_connection(self.bus, WATCHER, Gio.BusNameWatcherFlags.NONE,
                                         lambda *_a: self._register(), None)

    def stop(self):
        if self.registered_id:
            self.bus.unregister_object(self.registered_id)
            self.menu.stop()
        if self.owner_id:
            Gio.bus_unown_name(self.owner_id)
        self.registered_id = self.owner_id = 0

    def _register(self):
        self.bus.call(WATCHER, "/StatusNotifierWatcher", WATCHER, "RegisterStatusNotifierItem",
                      GLib.Variant("(s)", (self.name,)), None, Gio.DBusCallFlags.NONE, 2000, None,
                      lambda bus, result: self._registered(bus, result))

    @staticmethod
    def _registered(bus, result):
        try:
            bus.call_finish(result)
        except GLib.Error as error:
            log.warning("The panel did not accept the tray icon: %s", error.message)

    def update(self, snapshot):
        """Show the devices' batteries; hide the icon when there is nothing to show or it is turned off."""
        config = snapshot["config"]
        threshold = config.get("low_battery", 15)
        rows, lowest = [], None
        for device in snapshot["devices"]:
            battery = device.get("online") and device.get("state", {}).get("battery")
            if not battery:
                continue
            percent, charging = battery["percent"], battery["charging"]
            rows.append(f"{device['name']}: {percent}%" + (", charging" if charging else ""))
            if lowest is None or percent < lowest[1]:
                lowest = (device.get("kind", "mouse"), percent, charging)
        status = "Active" if rows and config.get("tray", True) else "Passive"
        if lowest:
            kind, percent, charging = lowest
            low = not charging and percent <= threshold
            name = f"knurl-{'keyboard' if kind == 'keyboard' else 'mouse'}-{round(percent / 10) * 10}{'-low' if low else ''}"
            path = self.folder / f"{name}.svg"
            if not path.exists():
                path.write_text(icon_svg(kind, round(percent / 10) * 10, low))
            if low and status == "Active":
                status = "NeedsAttention"
            self._set("icon", name, "NewIcon")
        self._set("tooltip", ("Knurl", "\n".join(rows) or "No devices connected"), "NewToolTip")
        self.menu.update(snapshot)
        if status != self.status:
            self.status = status
            self._emit("NewStatus", GLib.Variant("(s)", (status,)))

    def _set(self, field, value, signal):
        if getattr(self, field) != value:
            setattr(self, field, value)
            self._emit(signal)

    def _emit(self, signal, args=None):
        if self.registered_id:
            self.bus.emit_signal(None, PATH, "org.kde.StatusNotifierItem", signal, args)

    def _get(self, _bus, _sender, _path, _iface, prop):
        values = {
            "Category": GLib.Variant("s", "Hardware"), "Id": GLib.Variant("s", "knurl"),
            "Title": GLib.Variant("s", "Knurl"), "Status": GLib.Variant("s", self.status),
            "WindowId": GLib.Variant("i", 0), "IconName": GLib.Variant("s", self.icon),
            "IconThemePath": GLib.Variant("s", str(self.base)), "IconPixmap": GLib.Variant("a(iiay)", []),
            "OverlayIconName": GLib.Variant("s", ""), "AttentionIconName": GLib.Variant("s", self.icon),
            "ToolTip": GLib.Variant("(sa(iiay)ss)", (self.icon, [], *self.tooltip)),
            "ItemIsMenu": GLib.Variant("b", False), "Menu": GLib.Variant("o", "/MenuBar"),
        }
        return values.get(prop)

    def _fresh_token(self):
        token, when = self.token
        self.token = ("", 0.0)  # a token is good for one activation
        return token if token and time.monotonic() - when < 10 else ""

    def _call(self, _bus, _sender, _path, _iface, method, args, invocation):
        # Right click shows the menu, which the panel draws from /MenuBar.
        if method == "ProvideXdgActivationToken":
            # Wayland only lets a window come to the front with a token from the click that asked for it.
            # Plasma sends one just before Activate.
            self.token = (args.unpack()[0], time.monotonic())
        elif method in ("Activate", "SecondaryActivate"):
            self.open_window(self.bus, self._fresh_token())
        invocation.return_value(None)

    def _action(self, action):
        if action == "open":
            self.open_window(self.bus, self._fresh_token())
        elif self.on_action:
            self.on_action(action)

    @staticmethod
    def open_window(bus=None, token=""):
        """Bring the window forward at once if it is open; otherwise start it.

        `token` is the panel's activation token: with it the window may come to the front."""
        platform = {"activation-token": GLib.Variant("s", token),
                    "desktop-startup-id": GLib.Variant("s", token)} if token else {}
        if bus is not None:
            try:
                owner = bus.call_sync("org.freedesktop.DBus", "/org/freedesktop/DBus", "org.freedesktop.DBus",
                                      "NameHasOwner", GLib.Variant("(s)", (APP_ID,)), None,
                                      Gio.DBusCallFlags.NONE, 500, None).unpack()[0]
                if owner:
                    bus.call(APP_ID, "/" + APP_ID.replace(".", "/"), "org.freedesktop.Application", "Activate",
                             GLib.Variant("(a{sv})", (platform,)), None, Gio.DBusCallFlags.NO_AUTO_START, 1000, None,
                             None)
                    return
            except GLib.Error:
                pass  # fall back to starting it
        app = Gio.DesktopAppInfo.new(f"{APP_ID}.desktop")
        try:
            if app:
                context = Gio.AppLaunchContext()
                if token:
                    context.setenv("XDG_ACTIVATION_TOKEN", token)
                    context.setenv("DESKTOP_STARTUP_ID", token)
                app.launch([], context)
            else:
                GLib.spawn_async(["knurl"], flags=GLib.SpawnFlags.SEARCH_PATH)
        except GLib.Error as error:
            log.warning("Cannot open Knurl: %s", error.message)
