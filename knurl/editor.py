"""Small dialogs for details the window cannot show inline."""

from gi.repository import Adw, Gio, Gtk

from .actions import key_label, validate_action

MODIFIERS = ["KEY_LEFTCTRL", "KEY_LEFTSHIFT", "KEY_LEFTALT", "KEY_RIGHTALT", "KEY_LEFTMETA",
             "KEY_RIGHTCTRL", "KEY_RIGHTSHIFT", "KEY_RIGHTMETA"]


def key_names():
    from evdev import ecodes
    names = {}
    for value, name in ecodes.KEY.items():
        names[value] = name if isinstance(name, str) else name[0]
    names[113] = "KEY_MUTE"
    return names


def toolbar(title, child, *buttons):
    view, header = Adw.ToolbarView(), Adw.HeaderBar(title_widget=Adw.WindowTitle(title=title))
    for button in buttons:
        header.pack_end(button)
    view.add_top_bar(header)
    view.set_content(child)
    return view


def row(title, subtitle="", on_click=None, icon="go-next-symbolic"):
    item = Adw.ActionRow(title=title, subtitle=subtitle, use_markup=False)
    if on_click:
        item.set_activatable(True)
        item.add_suffix(Gtk.Image.new_from_icon_name(icon))
        item.connect("activated", lambda _r: on_click())
    return item


class ShortcutDialog(Adw.Dialog):
    """Records a key combination."""

    def __init__(self, on_done):
        super().__init__(title="Record shortcut", content_width=400, content_height=270)
        self.on_done, self.keys, self.down, self.names = on_done, [], set(), key_names()
        self.page = Adw.StatusPage(title="Press a shortcut",
                                   description="Keys your desktop reserves may not arrive here. "
                                               "Add Super with the switch below.")
        self.super = Adw.SwitchRow(title="Include Super")
        self.super.connect("notify::active", lambda *_: self._show())
        group = Adw.PreferencesGroup(margin_start=16, margin_end=16, margin_bottom=16)
        group.add(self.super)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        box.append(self.page)
        box.append(group)
        self.save = Gtk.Button(label="Use", css_classes=["suggested-action"], sensitive=False)
        self.save.connect("clicked", lambda _b: (self.close(), self.on_done({"type": "keys", "keys": self._all()})))
        self.set_child(toolbar("Record shortcut", box, self.save))
        keys = Gtk.EventControllerKey(propagation_phase=Gtk.PropagationPhase.CAPTURE)
        keys.connect("key-pressed", self._pressed)
        keys.connect("key-released", self._released)
        self.add_controller(keys)

    def _all(self):
        rest = [k for k in self.keys if k != "KEY_LEFTMETA"]
        return (["KEY_LEFTMETA"] if self.super.get_active() or len(rest) < len(self.keys) else []) + rest

    def _pressed(self, _controller, _keyval, keycode, _state):
        name = self.names.get(keycode - 8)  # X and Wayland keycodes are evdev codes plus 8
        if name:
            if not self.down:
                self.keys = []
            self.down.add(name)
            if name not in self.keys:
                self.keys.append(name)
                self.keys.sort(key=lambda k: MODIFIERS.index(k) if k in MODIFIERS else len(MODIFIERS))
            self._show()
        return True

    def _released(self, _controller, _keyval, keycode, _state):
        self.down.discard(self.names.get(keycode - 8))

    def _show(self):
        keys = self._all()
        self.page.set_title(" + ".join(map(key_label, keys)) or "Press a shortcut")
        self.save.set_sensitive(bool(keys))


class EntryDialog(Adw.Dialog):
    """Asks for one line of text and turns it into an action."""

    def __init__(self, title, label, hint, build, on_done, text=""):
        super().__init__(title=title, content_width=420)
        self.build, self.on_done = build, on_done
        self.entry = Adw.EntryRow(title=label, text=text, show_apply_button=False)
        self.entry.connect("entry-activated", lambda _e: self._save())
        group = Adw.PreferencesGroup(description=hint, margin_top=12, margin_bottom=20, margin_start=16, margin_end=16)
        group.add(self.entry)
        self.error = Gtk.Label(css_classes=["error"], visible=False, wrap=True, margin_bottom=12)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        box.append(group)
        box.append(self.error)
        save = Gtk.Button(label="Use", css_classes=["suggested-action"])
        save.connect("clicked", lambda _b: self._save())
        self.set_child(toolbar(title, box, save))

    def _save(self):
        try:
            action = self.build(self.entry.get_text())
            if isinstance(action, dict):
                validate_action(action, in_sequence=action["type"] in ("text", "wait"))
        except (ValueError, KeyError) as error:
            self.error.set_text(str(error).capitalize())
            return self.error.set_visible(True)
        self.close()
        self.on_done(action)


def dpi_action(text):
    try:
        return {"type": "dpi", "values": [int(v) for v in text.replace(",", " ").split()]}
    except ValueError:
        raise ValueError("enter numbers such as 800, 1600") from None


def text_dialog(parent, title, label, hint, on_done, text=""):
    def build(value):
        if not value.strip():
            raise ValueError("enter a value")
        return value.strip()
    EntryDialog(title, label, hint, build, on_done, text).present(parent)


def confirm(parent, heading, body, label, on_yes):
    dialog = Adw.AlertDialog(heading=heading, body=body)
    dialog.add_response("cancel", "Cancel")
    dialog.add_response("yes", label)
    dialog.set_response_appearance("yes", Adw.ResponseAppearance.DESTRUCTIVE)
    dialog.connect("response", lambda _d, response: on_yes() if response == "yes" else None)
    dialog.present(parent)


def app_matches(app_id, wm_class=None):
    """Window classes an installed application may use, depending on the desktop."""
    base = app_id.removesuffix(".desktop").lower()
    names = [base, (wm_class or "").lower(), base.rsplit(".", 1)[-1]]
    return list(dict.fromkeys(n for n in names if n))


def installed_apps():
    """[(name, icon, window classes)] for applications the user can open."""
    found = []
    for app in Gio.AppInfo.get_all():
        if app.should_show() and app.get_id():
            wm_class = app.get_startup_wm_class() if hasattr(app, "get_startup_wm_class") else None
            found.append((app.get_display_name(), app.get_icon(), app_matches(app.get_id(), wm_class)))
    return sorted(found, key=lambda a: a[0].lower())


def app_icons():
    return {m: symbol for _name, symbol, matches in reversed(installed_apps()) if symbol for m in matches}


class AppDialog(Adw.Dialog):
    """Picks an installed application, or the one that was last focused."""

    def __init__(self, focused, on_done):
        super().__init__(title="Add an application", content_width=420, content_height=560)
        self.on_done, self.rows = on_done, []
        search = Gtk.SearchEntry(placeholder_text="Search applications", margin_start=16, margin_end=16, margin_top=6)
        search.connect("search-changed", self._filter)
        page, group = Adw.PreferencesPage(vexpand=True), Adw.PreferencesGroup()
        apps = installed_apps()
        if focused and not any(focused.lower() in m for _n, _i, m in apps):
            apps.insert(0, (focused, None, [focused.lower()]))
        for name, symbol, matches in apps:
            item = row(name, "", lambda n=name, m=matches: self._done(n, m), "list-add-symbolic")
            image = Gtk.Image(gicon=symbol, pixel_size=28) if symbol else Gtk.Image(
                icon_name="application-x-executable", pixel_size=28)
            item.add_prefix(image)
            group.add(item)
            self.rows.append((item, f"{name} {' '.join(matches)}".lower()))
        page.add(group)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        box.append(search)
        box.append(page)
        self.set_child(toolbar("Add an application", box))

    def _filter(self, entry):
        query = entry.get_text().lower().strip()
        for item, text in self.rows:
            item.set_visible(query in text)

    def _done(self, name, matches):
        self.close()
        self.on_done(name, matches)
