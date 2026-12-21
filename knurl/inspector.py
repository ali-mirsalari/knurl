"""The side panel that edits the selected part, and the action library in it."""

from dataclasses import dataclass, field
from typing import Callable

from gi.repository import Adw, Gtk, Pango

from .actions import PRESETS, describe
from .editor import EntryDialog, ShortcutDialog, dpi_action
from .theme import icon

GROUP_ICONS = {"Editing": "document-edit-symbolic", "Browsing": "web-browser-symbolic",
               "Media": "media-playback-start-symbolic", "Desktop": "video-display-symbolic",
               "Mouse": "input-mouse-symbolic"}
PRESET_ICONS = {
    "play": "media-playback-start-symbolic", "next": "media-skip-forward-symbolic",
    "previous": "media-skip-backward-symbolic", "volume_up": "audio-volume-high-symbolic",
    "volume_down": "audio-volume-low-symbolic", "mute": "audio-volume-muted-symbolic",
    "mic_mute": "microphone-sensitivity-muted-symbolic", "brightness_up": "display-brightness-symbolic",
    "brightness_down": "display-brightness-symbolic", "overview": "view-app-grid-symbolic",
    "show_desktop": "user-desktop-symbolic", "desktop_next": "go-next-symbolic", "desktop_prev": "go-previous-symbolic",
    "maximize": "window-maximize-symbolic", "minimize": "window-minimize-symbolic", "close_window": "window-close-symbolic",
    "launcher": "view-app-grid-symbolic", "screenshot": "camera-photo-symbolic", "lock": "system-lock-screen-symbolic",
    "copy": "edit-copy-symbolic", "paste": "edit-paste-symbolic", "cut": "edit-cut-symbolic",
    "undo": "edit-undo-symbolic", "redo": "edit-redo-symbolic", "back": "go-previous-symbolic",
    "forward": "go-next-symbolic", "new_tab": "tab-new-symbolic", "close_tab": "window-close-symbolic",
}


def action_icon(action):
    """An icon for an action, matching the library's."""
    from .actions import PRESETS
    kind = (action or {}).get("type", "default")
    if kind == "preset":
        return PRESET_ICONS.get(action["id"]) or GROUP_ICONS.get(PRESETS[action["id"]][1], "system-run-symbolic")
    return {"default": "edit-undo-symbolic", "nothing": "action-unavailable-symbolic", "keys": "input-keyboard-symbolic",
            "launch": "system-run-symbolic", "dpi": "input-mouse-symbolic", "host": "computer-symbolic",
            "sequence": "view-list-ordered-symbolic", "ring": "view-grid-symbolic", "ratchet": "object-rotate-right-symbolic",
            "text": "insert-text-symbolic"}.get(kind, "system-run-symbolic")


PAD = {"up": ("Up", 1, 0, "go-up-symbolic"), "left": ("Left", 0, 1, "go-previous-symbolic"),
       "tap": ("Press", 1, 1, "media-record-symbolic"), "right": ("Right", 2, 1, "go-next-symbolic"),
       "down": ("Down", 1, 2, "go-down-symbolic")}


@dataclass
class Target:
    """Something an action can be assigned to."""
    title: str
    own: Callable            # the action set here, or None
    store: Callable          # store(action or None)
    base: Callable = lambda: None  # the action inherited from all applications
    inherits: bool = False
    gestures: bool = False
    default: bool = True
    hosts: list = field(default_factory=list)


def same(a, b):
    return (a or {"type": "default"}) == (b or {"type": "default"})


class Library(Gtk.Box):
    """Searchable actions. Those that need details ask for them first."""

    def __init__(self, on_choose, sequences=(), hosts=(), default=True, steps=False):
        super().__init__(orientation=Gtk.Orientation.VERTICAL)
        self.on_choose, self.sequences, self.current = on_choose, sequences, None
        self.groups, self.kinds = [], {}
        self.search = Gtk.SearchEntry(placeholder_text="Search actions", margin_start=14, margin_end=14, margin_bottom=8)
        self.search.connect("search-changed", self._filter)
        self.append(self.search)
        body = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, margin_start=8, margin_end=8, margin_bottom=12)
        self.empty = Gtk.Label(label="No matching action. Clear the search and record a keyboard shortcut instead.",
                               wrap=True, justify=Gtk.Justification.CENTER, css_classes=["dim-label"],
                               margin_top=24, margin_start=16, margin_end=16, visible=False)
        body.append(self.empty)

        custom = []
        if default:
            custom.append(("Device default", "edit-undo-symbolic", {"type": "default"}))
        if steps:
            custom += [("Type text…", "insert-text-symbolic", self._text), ("Wait…", "document-open-recent-symbolic", self._wait)]
        else:
            custom.append(("Do nothing", "action-unavailable-symbolic", {"type": "nothing"}))
        custom += [("Keyboard shortcut…", "input-keyboard-symbolic", self._shortcut),
                   ("Open app, file or command…", "system-run-symbolic", self._command)]
        self._group(body, "Custom", custom)
        device = [("Open action ring", "view-grid-symbolic", {"type": "ring"}),
                  ("Toggle wheel ratchet", "object-rotate-right-symbolic", {"type": "ratchet"}),
                  ("Cycle sensitivity…", "input-mouse-symbolic", self._dpi)]
        device += [(f"Switch to {h['name'] or 'computer'} ({i + 1})", "computer-symbolic", {"type": "host", "index": i})
                   for i, h in enumerate(hosts) if h["paired"]]
        self._group(body, "Device", device)
        if not steps and sequences:
            self._group(body, "Sequences", [(s["name"], "view-list-ordered-symbolic", {"type": "sequence", "id": s["id"]})
                                            for s in sequences])
        presets = {}
        for key, (label, group, _shortcut, _keys) in PRESETS.items():
            presets.setdefault(group, []).append((label, GROUP_ICONS[group], {"type": "preset", "id": key}))
        for name, items in presets.items():
            self._group(body, name, items)
        self.append(Gtk.ScrolledWindow(child=body, vexpand=True, hscrollbar_policy=Gtk.PolicyType.NEVER))

    def _group(self, body, title, items):
        heading = Gtk.Label(label=title, xalign=0, css_classes=["group-title"], margin_top=12, margin_start=10, margin_bottom=2)
        rows = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE)
        rows.connect("row-activated", lambda _l, r: r.action() if callable(r.action) else self.on_choose(dict(r.action)))
        for label, symbol, action in items:
            box = Gtk.Box(spacing=12)
            box.append(Gtk.Image.new_from_icon_name(icon(symbol, "system-run-symbolic")))
            box.append(Gtk.Label(label=label, xalign=0, hexpand=True, ellipsize=Pango.EllipsizeMode.END))
            tick = Gtk.Image.new_from_icon_name(icon("object-select-symbolic", "emblem-ok-symbolic"))
            tick.set_visible(False)
            box.append(tick)
            item = Gtk.ListBoxRow(child=box)
            item.action, item.tick, item.text = action, tick, f"{label} {title}".lower()
            rows.append(item)
            if callable(action):
                self.kinds[{self._shortcut: "keys", self._command: "launch", self._dpi: "dpi"}.get(action)] = item
        body.append(heading)
        body.append(rows)
        self.groups.append((heading, rows))

    def _rows(self):
        for _heading, rows in self.groups:
            item = rows.get_first_child()
            while item:
                yield item
                item = item.get_next_sibling()

    def set_current(self, action):
        self.current = action or {"type": "default"}
        custom = self.kinds.get(self.current["type"])
        for item in self._rows():
            on = item is custom or (not callable(item.action) and item.action == self.current)
            item.tick.set_visible(on)
            (item.add_css_class if on else item.remove_css_class)("current")

    def _filter(self, entry):
        words, found = entry.get_text().lower().split(), False
        for heading, rows in self.groups:
            any_here, item = False, rows.get_first_child()
            while item:
                match = all(w in item.text for w in words)
                item.set_visible(match)
                any_here |= match
                item = item.get_next_sibling()
            heading.set_visible(any_here)
            rows.set_visible(any_here)
            found |= any_here
        self.empty.set_visible(not found)

    # --- actions that need details, starting from the current ones

    def _ask(self, title, label, hint, build, text=""):
        EntryDialog(title, label, hint, build, self.on_choose, text).present(self)

    def _now(self, kind, key, fallback):
        return self.current[key] if self.current and self.current["type"] == kind else fallback

    def _shortcut(self):
        ShortcutDialog(self.on_choose).present(self)

    def _command(self):
        self._ask("Open app, file or command", "Command", "Any shell command. Start with xdg-open to open a file or web address.",
                  lambda t: {"type": "launch", "command": t}, self._now("launch", "command", ""))

    def _dpi(self):
        self._ask("Cycle sensitivity", "DPI values", "Each press moves to the next value.", dpi_action,
                  ", ".join(map(str, self._now("dpi", "values", [800, 1600, 3200]))))

    def _text(self):
        self._ask("Type text", "Text", "Typed as if on a US keyboard.", lambda t: {"type": "text", "text": t})

    def _wait(self):
        self._ask("Wait", "Milliseconds", "Up to 60000.", lambda t: {"type": "wait", "ms": int(t)}, "200")


class Inspector(Gtk.Box):
    def __init__(self, sequences):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, css_classes=["inspector"], width_request=330,
                         overflow=Gtk.Overflow.HIDDEN)
        self.sequences, self.target, self.direction, self._busy = sequences, None, "tap", False

    def show(self, target):
        self.target, self.direction = target, "tap"
        while child := self.get_first_child():
            self.remove(child)
        head = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4, css_classes=["heading-row"])
        head.append(Gtk.Label(label=target.title, xalign=0, css_classes=["panel-title"], wrap=True))
        self.summary = Gtk.Label(xalign=0, wrap=True, css_classes=["dim-label"])
        head.append(self.summary)
        self.reset = Gtk.Button(label="Use the all-applications action", halign=Gtk.Align.START, margin_top=6)
        self.reset.connect("clicked", lambda _b: target.store(None))
        head.append(self.reset)
        if target.gestures:
            self.mode = Adw.ToggleGroup(homogeneous=True, margin_top=10)
            for name, label in (("single", "One action"), ("gesture", "Gestures")):
                self.mode.add(Adw.Toggle(name=name, label=label))
            self.mode.connect("notify::active-name", self._mode_changed)
            head.append(self.mode)
            head.append(self._pad())
        self.append(head)
        self.library = Library(self._choose, self.sequences(), target.hosts, target.default)
        self.library.set_vexpand(True)
        self.append(self.library)
        self.sync()

    def _pad(self):
        self.pad = Gtk.Grid(row_homogeneous=True, column_homogeneous=True, row_spacing=6, column_spacing=6,
                            css_classes=["pad"], margin_top=10)
        self.pad_buttons = {}
        for direction, (name, column, row, symbol) in PAD.items():
            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
            box.append(Gtk.Image.new_from_icon_name(icon(symbol, "go-next-symbolic")))
            label = Gtk.Label(ellipsize=Pango.EllipsizeMode.END, max_width_chars=11, wrap=True, lines=2,
                              justify=Gtk.Justification.CENTER)
            box.append(label)
            button = Gtk.Button(child=box)
            button.connect("clicked", lambda _b, d=direction: self._aim(d))
            self.pad_buttons[direction] = (button, label, name)
            self.pad.attach(button, column, row, 1, 1)
        return self.pad

    def _aim(self, direction):
        self.direction = direction
        self.sync()

    @property
    def action(self):
        return self.target.own() or self.target.base()

    def sync(self):
        """Show the current action. Keeps search text and scroll position."""
        if not self.target:
            return
        action, own, sequences = self.action, self.target.own(), self.sequences()
        gesture = bool(action) and action["type"] == "gesture"
        self.reset.set_visible(self.target.inherits and own is not None)
        if self.target.gestures:
            self._busy = True
            self.mode.set_active_name("gesture" if gesture else "single")
            self._busy = False
            self.pad.set_visible(gesture)
            for direction, (button, label, name) in self.pad_buttons.items():
                sub = (action or {}).get("gestures", {}).get(direction)
                text = describe(sub, sequences) if sub else "Nothing"
                label.set_label(text)
                button.set_tooltip_text(f"{name}: {text}")
                (button.add_css_class if direction == self.direction else button.remove_css_class)("selected")
        if gesture:
            sub = action["gestures"].get(self.direction)
            self.summary.set_label("When you press it" if self.direction == "tap"
                                   else f"When you hold it and move {self.direction}")
            self.library.set_current(sub or {"type": "nothing"})
        else:
            note = " (from all applications)" if self.target.inherits and own is None and action else ""
            self.summary.set_label(describe(action, sequences) + note)
            self.library.set_current(action)

    def _mode_changed(self, group, _param):
        if self._busy:
            return
        action = self.action
        if group.get_active_name() == "gesture":
            plain = action and action["type"] not in ("default", "nothing")
            self.target.store({"type": "gesture", "gestures": {"tap": action} if plain else {}})
        else:
            self.target.store((action or {}).get("gestures", {}).get("tap") or {"type": "default"})

    def _choose(self, action):
        now = self.action
        if now and now["type"] == "gesture":
            gestures = dict(now["gestures"])
            if action["type"] in ("nothing", "default"):
                gestures.pop(self.direction, None)
            else:
                gestures[self.direction] = action
            action = {"type": "gesture", "gestures": gestures}
        if not same(action, now) or (self.target.inherits and self.target.own() is None):
            self.target.store(action)


class LibraryDialog(Adw.Dialog):
    """The same library, for adding a step to a sequence."""

    def __init__(self, title, on_choose, **options):
        super().__init__(title=title, content_width=420, content_height=600)
        view = Adw.ToolbarView(content=Library(lambda a: (self.close(), on_choose(a)), **options))
        view.add_top_bar(Adw.HeaderBar())
        self.set_child(view)
