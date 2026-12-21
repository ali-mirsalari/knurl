"""The tray icon's right-click menu, served over D-Bus (com.canonical.dbusmenu).

KDE Plasma, GNOME's AppIndicator extension and most other panels draw the
menu themselves from this description, so it looks native everywhere.
"""

from gi.repository import Gio, GLib

PATH = "/MenuBar"
INTERFACE = "com.canonical.dbusmenu"

XML = """<node><interface name="com.canonical.dbusmenu">
<property name="Version" type="u" access="read"/><property name="TextDirection" type="s" access="read"/>
<property name="Status" type="s" access="read"/><property name="IconThemePath" type="as" access="read"/>
<method name="GetLayout"><arg type="i" direction="in"/><arg type="i" direction="in"/>
<arg type="as" direction="in"/><arg type="u" direction="out"/><arg type="(ia{sv}av)" direction="out"/></method>
<method name="GetGroupProperties"><arg type="ai" direction="in"/><arg type="as" direction="in"/>
<arg type="a(ia{sv})" direction="out"/></method>
<method name="GetProperty"><arg type="i" direction="in"/><arg type="s" direction="in"/>
<arg type="v" direction="out"/></method>
<method name="Event"><arg type="i" direction="in"/><arg type="s" direction="in"/><arg type="v" direction="in"/>
<arg type="u" direction="in"/></method>
<method name="EventGroup"><arg type="a(isvu)" direction="in"/><arg type="ai" direction="out"/></method>
<method name="AboutToShow"><arg type="i" direction="in"/><arg type="b" direction="out"/></method>
<method name="AboutToShowGroup"><arg type="ai" direction="in"/><arg type="ai" direction="out"/>
<arg type="ai" direction="out"/></method>
<signal name="ItemsPropertiesUpdated"><arg type="a(ia{sv})"/><arg type="a(ias)"/></signal>
<signal name="LayoutUpdated"><arg type="u"/><arg type="i"/></signal>
<signal name="ItemActivationRequested"><arg type="i"/><arg type="u"/></signal>
</interface></node>"""


def entries(snapshot):
    """The menu for a state snapshot: a list of (label, props, action) rows; None is a separator."""
    rows, config = [], snapshot["config"]
    low = config.get("low_battery", 15)
    for device in snapshot["devices"]:
        icon = "input-keyboard" if device.get("kind") == "keyboard" else "input-mouse"
        battery = device.get("online") and device.get("state", {}).get("battery")
        if battery:
            percent = battery["percent"]
            note = " (charging)" if battery["charging"] else " (low)" if percent <= low else ""
            text = f"{device['name']}: {percent}%{note}"
        elif device.get("online"):
            text = device["name"]
        else:
            text = f"{device['name']}: not connected"
        rows.append((text, {"enabled": False, "icon-name": icon}, None))
    if rows:
        rows.append(None)
    rows.append(("Open Knurl", {"icon-name": "preferences-desktop-peripherals"}, "open"))
    # Same meaning as the switch at the bottom of the window: paused, buttons work as normal.
    if config.get("enabled", True):
        rows.append(("Pause Knurl", {"icon-name": "media-playback-pause"}, "toggle"))
    else:
        rows.append(("Resume Knurl", {"icon-name": "media-playback-start"}, "toggle"))
    if not config.get("tray", True):
        # Turned off in General: the panel keeps it among its hidden icons, so offer the way back.
        rows.append(("Always show in the panel", {"icon-name": "view-visible"}, "show"))
    rows.append(None)
    # The panel adds its own "Hide icon" entry; the General page turns the icon off for good.
    rows.append(("Quit Knurl", {"icon-name": "application-exit"}, "quit"))
    return rows


def _props(label, extra):
    values = {"label": GLib.Variant("s", label.replace("_", "__"))}  # "_" marks a mnemonic
    for key, value in extra.items():
        kind = "b" if isinstance(value, bool) else "i" if isinstance(value, int) else "s"
        values[key] = GLib.Variant(kind, value)
    return values


class TrayMenu:
    def __init__(self, bus, on_action):
        self.bus, self.on_action, self.registered_id = bus, on_action, 0
        self.revision, self.rows = 1, []

    def start(self):
        info = Gio.DBusNodeInfo.new_for_xml(XML).interfaces[0]
        self.registered_id = self.bus.register_object(PATH, info, self._call, self._get, None)

    def stop(self):
        if self.registered_id:
            self.bus.unregister_object(self.registered_id)
        self.registered_id = 0

    def update(self, snapshot):
        rows = entries(snapshot)
        if rows == self.rows:
            return
        self.rows, self.revision = rows, self.revision + 1
        if self.registered_id:
            self.bus.emit_signal(None, PATH, INTERFACE, "LayoutUpdated", GLib.Variant("(ui)", (self.revision, 0)))

    def _items(self):
        """(id, props) for every row; ids start at 1, the root is 0."""
        items = []
        for i, row in enumerate(self.rows, start=1):
            if row is None:
                items.append((i, {"type": GLib.Variant("s", "separator")}))
            else:
                items.append((i, _props(row[0], row[1])))
        return items

    def layout(self):
        children = [GLib.Variant("(ia{sv}av)", (i, props, [])) for i, props in self._items()]
        root = (0, {"children-display": GLib.Variant("s", "submenu")}, children)
        return GLib.Variant("(u(ia{sv}av))", (self.revision, root))

    def activate(self, item_id):
        if 1 <= item_id <= len(self.rows) and self.rows[item_id - 1] and self.rows[item_id - 1][2]:
            self.on_action(self.rows[item_id - 1][2])

    def _get(self, _bus, _sender, _path, _iface, prop):
        return {"Version": GLib.Variant("u", 3), "TextDirection": GLib.Variant("s", "ltr"),
                "Status": GLib.Variant("s", "normal"), "IconThemePath": GLib.Variant("as", [])}.get(prop)

    def _call(self, _bus, _sender, _path, _iface, method, args, invocation):
        args = args.unpack()
        if method == "GetLayout":
            invocation.return_value(self.layout())
        elif method == "GetGroupProperties":
            wanted = set(args[0])
            items = [(i, p) for i, p in self._items() if not wanted or i in wanted]
            invocation.return_value(GLib.Variant("(a(ia{sv}))", (items,)))
        elif method == "GetProperty":
            props = dict(self._items()).get(args[0], {})
            invocation.return_value(GLib.Variant("(v)", (props.get(args[1], GLib.Variant("s", "")),)))
        elif method == "Event":
            if args[1] == "clicked":
                self.activate(args[0])
            invocation.return_value(None)
        elif method == "EventGroup":
            for item_id, event, _data, _time in args[0]:
                if event == "clicked":
                    self.activate(item_id)
            invocation.return_value(GLib.Variant("(ai)", ([],)))
        elif method == "AboutToShow":
            invocation.return_value(GLib.Variant("(b)", (False,)))
        elif method == "AboutToShowGroup":
            invocation.return_value(GLib.Variant("(aiai)", ([], [])))
        else:
            invocation.return_value(None)
