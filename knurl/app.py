"""The settings window.

Pages are built once. Edits and news from the agent run the page's `syncs`, which
update the existing widgets, so nothing scrolls, closes or loses focus. A page is
rebuilt only when its structure changes, and then keeps its scroll position.
"""

import copy
import json
import uuid
from pathlib import Path

import gi

gi.require_version("Gdk", "4.0")
gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gdk, Gio, GLib, Gtk, Pango  # noqa: E402

from . import APP_ID, __version__, config as cfg, firmware, guides, logiops, solaar, system, theme  # noqa: E402
from .actions import describe  # noqa: E402
from .client import Client  # noqa: E402
from .controls import PSEUDO  # noqa: E402
from .editor import AppDialog, app_icons, confirm, row, text_dialog  # noqa: E402
from .inspector import Inspector, LibraryDialog, Target, action_icon  # noqa: E402
from .models import mouse_drawing  # noqa: E402
from .ring_stage import RingStage  # noqa: E402
from .keyboard import layout_for, slots_for as keyboard_slots  # noqa: E402
from .stage import Battery, DeviceStage, KeyboardStage, PartList, Picture, Thumb  # noqa: E402
from .theme import icon  # noqa: E402

SLICES = ("Top", "Top right", "Right", "Bottom right", "Bottom", "Bottom left", "Left", "Top left")
NOTES = {"ring": "Assign “Open action ring” to a button, then click a slice or press 1 to 8.",
         "sequences": "Chain actions together and run them with one press.",
         "general": "Battery warnings, backups and settings from other apps."}
TOOLS = (("ring", "Action ring", "view-grid-symbolic"), ("sequences", "Sequences", "view-list-ordered-symbolic"),
         ("general", "General", "preferences-system-symbolic"))


def clear(box):
    while child := box.get_first_child():
        box.remove(child)


def scrollers(widget):
    """Every scrolled area inside a widget, in a stable order."""
    found = [widget] if isinstance(widget, Gtk.ScrolledWindow) else []
    child = widget.get_first_child() if widget else None
    while child:
        found += scrollers(child)
        child = child.get_next_sibling()
    return found


def tab_bar(stack):
    """Text tabs with an underline for the open one, kept in step with the stack."""
    box = Gtk.Box(spacing=28, css_classes=["tabs"])
    buttons, first, pages = {}, None, stack.get_pages()
    for i in range(pages.get_n_items()):
        page = pages.get_item(i)
        button = Gtk.ToggleButton(label=page.get_title())
        if first:
            button.set_group(first)
        first = first or button
        button.connect("toggled", lambda b, n=page.get_name(): stack.set_visible_child_name(n) if b.get_active() else None)
        buttons[page.get_name()] = button
        box.append(button)

    def follow(*_args):
        name = stack.get_visible_child_name()
        if name in buttons:
            buttons[name].set_active(True)
    stack.connect("notify::visible-child-name", follow)
    follow()
    return box


def keep_page_scrolling(scale):
    """Let the wheel scroll the page instead of changing a slider under the pointer."""
    controllers = scale.observe_controllers()
    for item in [controllers.get_item(i) for i in range(controllers.get_n_items())]:
        if isinstance(item, Gtk.EventControllerScroll):
            scale.remove_controller(item)


class Window(Adw.ApplicationWindow):
    def __init__(self, app, client):
        super().__init__(application=app, title="Knurl", default_width=1320, default_height=820)
        self.set_size_request(440, 480)
        self.add_css_class("knurl")
        self.client, self.state, self.config = client, None, None
        self.selected, self.profile_id = None, "default"
        self.tabs, self.parts = {}, {}  # remembered tab and part, per page
        self._syncs, self._side_syncs, self._syncing = [], [], False
        self._save_timer = self._saving = 0
        self._structure = self._side = self._toast = None

        self.sidebar = Gtk.ListBox(css_classes=["navigation-sidebar"])
        self.sidebar.connect("row-activated", self._activated)
        side = Adw.ToolbarView()
        side.add_top_bar(Adw.HeaderBar())
        side.set_content(Gtk.ScrolledWindow(child=self.sidebar, hscrollbar_policy=Gtk.PolicyType.NEVER))
        side.add_bottom_bar(self._status_bar())

        self.heading = Gtk.Label(css_classes=["device-name"], ellipsize=Pango.EllipsizeMode.END,
                                 margin_start=10)
        self.header = Adw.HeaderBar(title_widget=Gtk.Box(), css_classes=["flat"])
        self.header.pack_start(self.heading)
        # A plain "?": icon themes draw "help" very differently (a lifebuoy, a book, an "i").
        self.help = Gtk.Button(label="?", tooltip_text="How this works",
                               valign=Gtk.Align.CENTER, css_classes=["flat", "circular", "help-button"])
        self.help.update_property([Gtk.AccessibleProperty.LABEL], ["How this works"])
        self.help.connect("clicked", lambda _b: self._show_guide())
        self.header.pack_end(self.help)
        self.action_bin = Adw.Bin()
        self.header.pack_end(self.action_bin)
        self.banner = Adw.Banner()
        self.banner.connect("button-clicked", lambda _b: self.reload())
        self.content = Adw.Bin(vexpand=True)
        main = Adw.ToolbarView()
        main.add_top_bar(self.header)
        main.add_top_bar(self.banner)
        main.set_content(self.content)
        self.split = Adw.NavigationSplitView(
            sidebar=Adw.NavigationPage(child=side, title="Knurl"),
            content=Adw.NavigationPage(child=main, title="Settings"), min_sidebar_width=220, max_sidebar_width=250)
        self.toasts = Adw.ToastOverlay(child=self.split)
        self.set_content(self.toasts)
        point = Adw.Breakpoint.new(Adw.BreakpointCondition.parse("max-width: 720sp"))
        point.add_setter(self.split, "collapsed", True)
        self.add_breakpoint(point)
        # Closing ends the window's process, so a closed window uses no memory
        # (a hidden one would keep about 220 MB). The background service keeps running either way.
        client.on_changed(self.reload)
        self.reload()

    # --- data

    def reload(self):
        if self._save_timer or self._saving:
            return  # our own edit is on its way; we reload once it is saved
        try:
            self.state = self.client.state()
        except GLib.Error as error:
            return self._agent_down(error.message)
        self._starting = 0
        self.config = self.state["config"]
        if self.profile_id not in [p["id"] for p in self.config["profiles"]]:
            self.profile_id = "default"
        self.refresh()

    def refresh(self):
        """Bring the window up to date, rebuilding only what changed shape."""
        rival, errors = self.state["rival"], self.state["errors"]
        self.banner.set_title(
            f"{rival} is running, so changes are saved but not applied. Quit {rival} to apply them." if rival
            else "Knurl can’t open a Logitech device. Add the udev rule from the README, then reconnect it.")
        self.banner.set_revealed(bool(rival or errors))
        side = [(d["key"], d["name"], d["kind"]) for d in self.state["devices"]]
        if side != self._side:
            self._side = side
            self._fill_sidebar()
        structure = self._structure_now()
        if structure != self._structure:
            self.show_page()
        else:
            self._run_syncs(self._syncs)
        self._run_syncs(self._side_syncs)

    def _structure_now(self):
        devices = [{k: v for k, v in d.items() if k != "state"} | {"hosts": d.get("state", {}).get("hosts")}
                   for d in self.state["devices"]]
        profiles = [(p["id"], p["name"]) for p in self.config["profiles"]]
        return json.dumps([self.selected, self.profile_id, devices, profiles, self.config["sequences"]])

    def _run_syncs(self, syncs):
        self._syncing = True
        try:
            for sync in syncs:
                sync()
        finally:
            self._syncing = False

    def commit(self, message=None, undo=None, delay=0):
        """Save the edited config, after `delay` ms without further edits."""
        if self._save_timer:
            GLib.source_remove(self._save_timer)
            self._save_timer = 0
        if delay:
            self._save_timer = GLib.timeout_add(delay, self._send)
        else:
            self._send()
        self.refresh()
        if message:
            self.toast(message, undo)

    def _send(self):
        self._save_timer = 0
        self._saving += 1
        self.client.set_config(self.config, self._sent)
        return False

    def _sent(self, error):
        self._saving -= 1
        if error:
            self.toast(f"Not saved: {error}")
        self.reload()

    def toast(self, text, undo=None):
        if self._toast:
            self._toast.dismiss()
        self._toast = toast = Adw.Toast(title=text, use_markup=False, timeout=4)
        if undo:
            toast.set_button_label("Undo")
            toast.connect("button-clicked", lambda _t: (undo(), self.commit()))
        toast.connect("dismissed", lambda t: setattr(self, "_toast", None) if self._toast is t else None)
        self.toasts.add_toast(toast)

    def _agent_down(self, detail):
        """The background service is not answering: start it, wait for it, and only then give up."""
        self._structure = None
        self._side = None  # rebuild the sidebar once the service is back
        attempts = getattr(self, "_starting", 0)
        self.banner.set_revealed(False)  # its news is from before the service stopped
        if hasattr(self, "_status_down"):
            self._status_down("Starting…" if attempts < 15 else "Not running")
        if attempts == 0:
            self.client.start_service(lambda _error: None)
        if attempts < 15:
            self._starting = attempts + 1
            if attempts == 0:
                page = Adw.StatusPage(title="Starting Knurl’s background service…",
                                      description="Your devices will appear in a moment.")
                page.set_child(Adw.Spinner(width_request=32, height_request=32, halign=Gtk.Align.CENTER))
                self.content.set_child(page)
            GLib.timeout_add(1000, lambda: self.reload() and False)
            return
        self._starting = 0
        page = Adw.StatusPage(icon_name="dialog-warning-symbolic", title="Knurl’s background service didn’t start",
                              description=GLib.markup_escape_text(
                                  "Your devices work as normal, without Knurl’s settings. Try again, or check "
                                  f"“journalctl --user -u knurl” for the reason.\n\n{detail}"))
        retry = Gtk.Button(label="Try again", halign=Gtk.Align.CENTER, css_classes=["pill", "suggested-action"])
        retry.connect("clicked", lambda _b: self.reload())
        page.set_child(retry)
        self.content.set_child(page)

    # --- sidebar

    def _status_bar(self):
        box = Gtk.Box(spacing=12, css_classes=["status"])
        text = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, hexpand=True, valign=Gtk.Align.CENTER)
        title = Gtk.Label(xalign=0, ellipsize=Pango.EllipsizeMode.END)
        detail = Gtk.Label(xalign=0, css_classes=["caption", "dim-label"], ellipsize=Pango.EllipsizeMode.END)
        text.append(title)
        text.append(detail)
        box.append(text)
        switch = Gtk.Switch(valign=Gtk.Align.CENTER, tooltip_text="Apply Knurl’s settings and bindings")
        box.append(switch)

        def down(text):
            title.set_label("Background service off")
            detail.set_label(text)
            switch.set_visible(False)

        def sync():
            switch.set_visible(True)
            enabled, rival = self.config["enabled"], self.state["rival"]
            title.set_label(f"Waiting for {rival}" if rival else "Knurl is on" if enabled else "Knurl is off")
            profile = next((p["name"] for p in self.config["profiles"] if p["id"] == self.state["profile"]), "")
            detail.set_label("It controls your devices" if rival else profile if enabled else "Buttons work as normal")
            switch.set_active(enabled)

        def toggled(_switch, _param):
            if not self._syncing and self.config:  # nothing to change while the service is down
                self.config["enabled"] = switch.get_active()
                self.commit()
        switch.connect("notify::active", toggled)
        self._status_sync, self._status_down = sync, down
        down("Starting…")  # until the service first answers
        return box

    def _fill_sidebar(self):
        clear(self.sidebar)
        self._side_syncs = [self._status_sync]
        keys = [f"device:{k}" for k, _n, _t in self._side] + [t[0] for t in TOOLS]
        if self.selected not in keys:
            online = next((f"device:{d['key']}" for d in self.state["devices"] if d["online"]), None)
            self.selected = online or keys[0]
        if self._side:
            self._side_section("Devices")
        for key, name, kind in self._side:
            self._side_row(f"device:{key}", name, None, key, kind=kind)
        self._side_section("Tools")
        for key, name, symbol in TOOLS:
            self._side_row(key, name, symbol)

    def _side_section(self, title):
        item = Gtk.ListBoxRow(child=Gtk.Label(label=title, xalign=0, css_classes=["side-section"]),
                              selectable=False, activatable=False, focusable=False)
        item.key = None
        self.sidebar.append(item)

    def _thumb(self, name, kind):
        model = mouse_drawing({"name": name, "kind": kind})
        return Thumb(kind, Picture(model[0]) if model else None)

    def _side_row(self, key, name, symbol, device_key=None, kind=None):
        box = Gtk.Box(spacing=12, margin_top=6 if device_key else 4, margin_bottom=6 if device_key else 4)
        if device_key:
            box.append(self._thumb(name, kind))
        else:
            box.append(Gtk.Image(icon_name=icon(symbol, "preferences-system-symbolic"), margin_start=4, margin_end=4))
        text = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, valign=Gtk.Align.CENTER, spacing=2)
        text.append(Gtk.Label(label=name, xalign=0, ellipsize=Pango.EllipsizeMode.END, tooltip_text=name,
                              css_classes=["side-name"] if device_key else []))
        box.append(text)
        if device_key:
            line = Gtk.Box(spacing=6)
            battery, note = Battery(), Gtk.Label(xalign=0)
            line.append(battery)
            line.append(note)
            text.append(line)

            def sync():
                device = next((d for d in self.state["devices"] if d["key"] == device_key), None)
                level = device and device["online"] and device.get("state", {}).get("battery")
                low = bool(level) and not level["charging"] and level["percent"] <= self.config["low_battery"]
                battery.set_visible(bool(level))
                if level:
                    battery.set(level["percent"], level["charging"], low)
                note.set_label("Not connected" if not device or not device["online"] else "Connected" if not level
                               else f"{level['percent']}%" + (" · charging" if level["charging"] else ""))
                note.set_css_classes(["side-note"] + (["low"] if low else []))
            self._side_syncs.append(sync)
        item = Gtk.ListBoxRow(child=box)
        item.key = key
        self.sidebar.append(item)
        if key == self.selected:
            self.sidebar.select_row(item)

    def _activated(self, _list, item):
        if item.key != self.selected:
            self.selected = item.key
            self.show_page(keep_scroll=False)
        self.split.set_show_content(True)

    # --- pages

    @property
    def device(self):
        return next((d for d in self.state["devices"] if f"device:{d['key']}" == self.selected), None)

    def show_page(self, keep_scroll=True):
        offsets = [s.get_vadjustment().get_value() for s in scrollers(self.content)] if keep_scroll else []
        self._syncs, self._structure = [], self._structure_now()
        self.header.set_title_widget(Gtk.Box())
        self.action_bin.set_child(None)
        device = self.device
        name = device["name"] if device else dict((t[0], t[1]) for t in TOOLS)[self.selected]
        self.heading.set_label("")
        item = self.sidebar.get_first_child()
        while item:
            if item.key == self.selected:
                self.sidebar.select_row(item)
            item = item.get_next_sibling()
        self.heading.set_tooltip_text(name)
        if not device:
            page = getattr(self, f"_page_{self.selected}")()
            action = self.action_bin.get_child()
            self.action_bin.set_child(None)
            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
            box.append(self._tool_hero(name, NOTES[self.selected], action))
            page.set_vexpand(True)
            box.append(page)
            page = box
        elif device["online"]:
            page = self._page_device(device)
        else:
            page = Adw.StatusPage(icon_name=icon("network-wireless-offline-symbolic", "network-offline-symbolic"),
                                  title=f"{GLib.markup_escape_text(name)} isn’t connected",
                                  description="Turn it on, or press its Easy-Switch button for this computer. "
                                              "Its settings are kept.")
        self.content.set_child(page)
        self._run_syncs(self._syncs)
        if any(offsets):
            self._restore_scroll(offsets)

    def _restore_scroll(self, offsets):
        tries = [20]

        def tick(_widget, _clock):
            # A new page has no height until it is laid out, so wait for that.
            tries[0] -= 1
            pending = False
            for area, offset in zip(scrollers(self.content), offsets):
                adjustment = area.get_vadjustment()
                adjustment.set_value(offset)
                pending |= abs(adjustment.get_value() - offset) > 1
            return pending and tries[0] > 0
        self.content.add_tick_callback(tick)

    def _page_device(self, device):
        stack, selected = Adw.ViewStack(), self.selected
        keyboard = device["kind"] == "keyboard"
        groups = [g for g in (self._pointer_group(device), self._wheel_group(device), self._thumb_group(device),
                              self._light_group(device), self._keys_group(device)) if g]
        if device["controls"] or device["thumb_wheel"]:
            stack.add_titled(self._page_bindings(device), "bindings", "Keys" if keyboard else "Buttons")
        if groups:
            stack.add_titled(self._beside(device, self._preferences(groups)), "settings",
                             "Keyboard" if keyboard else "Pointer and wheels")
        if device["state"].get("hosts"):
            stack.add_titled(self._beside(device, self._preferences([self._hosts_group(device)])), "computers",
                             "Computers")
        stack.add_titled(self._beside(device, self._preferences(self._about_groups(device))), "device", "Device")
        if self.tabs.get(selected) and stack.get_child_by_name(self.tabs[selected]):
            stack.set_visible_child_name(self.tabs[selected])
        stack.connect("notify::visible-child-name",
                      lambda s, _p: self.tabs.__setitem__(selected, s.get_visible_child_name()))
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        box.append(self._hero(device, tab_bar(stack)))
        stack.set_vexpand(True)
        box.append(stack)
        return box

    def _hero(self, device, switcher):
        """The device's name and condition, with its tabs beside them."""
        title = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        title.append(Gtk.Label(label=device["name"], xalign=0, css_classes=["hero-title"],
                               ellipsize=Pango.EllipsizeMode.END))
        chips = Gtk.Box(spacing=8)
        online = Gtk.Box(spacing=6, css_classes=["chip"])
        online.append(Gtk.Label(label="●", css_classes=["dot-on"]))
        online.append(Gtk.Label(label="Connected"))
        power = Gtk.Box(spacing=6, css_classes=["chip"])
        battery, level_text = Battery(), Gtk.Label()
        power.append(battery)
        power.append(level_text)
        chips.append(online)
        chips.append(power)
        title.append(chips)

        def sync():
            current = next((d for d in self.state["devices"] if d["key"] == device["key"]), device)
            level = current.get("state", {}).get("battery")
            power.set_visible(bool(level))
            if level:
                low = not level["charging"] and level["percent"] <= self.config["low_battery"]
                battery.set(level["percent"], level["charging"], low)
                level_text.set_label(f"{level['percent']}%" + (", charging" if level["charging"] else ""))
                (power.add_css_class if low else power.remove_css_class)("low")
        self._syncs.append(sync)
        hero = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, css_classes=["hero"])
        hero.append(title)
        hero.append(Gtk.ScrolledWindow(child=switcher, vscrollbar_policy=Gtk.PolicyType.NEVER,
                                       hscrollbar_policy=Gtk.PolicyType.EXTERNAL, css_classes=["tabs-line"]))
        return hero

    def _show_guide(self):
        device = self.device if self.state else None
        where = (self.selected, self.tabs.get(self.selected), device and device.get("kind"))
        guide = guides.guide_for(*where)
        if not guide:
            return
        numbered = guides.numbered(*where)
        title, intro, steps, example = guide
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=16, margin_top=8, margin_bottom=24,
                      margin_start=24, margin_end=24)
        box.append(Gtk.Label(label=intro, xalign=0, wrap=True, css_classes=["body"]))
        listing = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        for number, step in enumerate(steps, start=1):
            line = Gtk.Box(spacing=12)
            line.append(Gtk.Label(label=str(number) if numbered else "•", valign=Gtk.Align.START, width_chars=2,
                                  css_classes=["guide-number", "numeric"]))
            line.append(Gtk.Label(label=step, xalign=0, wrap=True, hexpand=True))
            listing.append(line)
        box.append(listing)
        tip = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4, css_classes=["card", "guide-example"])
        tip.append(Gtk.Label(label="Example", xalign=0, css_classes=["heading"]))
        tip.append(Gtk.Label(label=example, xalign=0, wrap=True))
        box.append(tip)
        view = Adw.ToolbarView(content=box)
        view.add_top_bar(Adw.HeaderBar())
        dialog = Adw.Dialog(title=title, content_width=460, child=view)
        dialog.present(self)

    def _tool_hero(self, title, note, action):
        """The same header for tool pages: title, what the page is for, and its main action."""
        hero = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, css_classes=["hero"])
        top = Gtk.Box(spacing=12)
        text = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4, hexpand=True)
        text.append(Gtk.Label(label=title, xalign=0, css_classes=["hero-title"], ellipsize=Pango.EllipsizeMode.END))
        text.append(Gtk.Label(label=note, xalign=0, wrap=True, css_classes=["hero-note"]))
        top.append(text)
        if action:
            action.add_css_class("suggested-action")
            action.set_valign(Gtk.Align.CENTER)
            top.append(action)
        hero.append(top)
        hero.append(Gtk.Box(css_classes=["tabs-line", "rule"]))
        return hero

    def _beside(self, device, page):
        """A tab's content with the device beside it: its picture and a few live facts.

        Every settings tab uses this, so the page always has the device to anchor it. Narrow windows hide the column."""
        column = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=20, width_request=280, margin_start=24,
                         margin_top=20, margin_bottom=24, valign=Gtk.Align.START, hexpand=False,
                         css_classes=["device-column"])
        model = mouse_drawing(device)
        if model:
            picture = Picture(model[0])
            area = Gtk.DrawingArea(content_width=280, content_height=300)

            def draw(_a, ctx, w, h):
                pw, ph = picture.size
                scale = min(w / pw, h / ph)
                picture.paint(ctx, (w - pw * scale) / 2, 0, pw * scale, ph * scale)
            area.set_draw_func(draw)
            column.append(area)
        elif device["kind"] == "keyboard" and len(keyboard_slots(device["controls"], layout_for(device["name"]))) \
                == len(device["controls"]):
            art = KeyboardStage([], lambda _k: ("", False), lambda _k: None, device["controls"],
                                layout_for(device["name"]))
            art.set_size_request(280, 124)
            art.set_vexpand(False)
            art.set_can_target(False)
            column.append(art)
        column.append(self._facts(device))
        page.set_hexpand(True)
        box = Gtk.Box()
        box.append(column)
        box.append(page)
        holder = Adw.BreakpointBin(child=box, width_request=360, height_request=300)
        narrow = Adw.Breakpoint.new(Adw.BreakpointCondition.parse("max-width: 820px"))
        narrow.add_setter(column, "visible", False)
        holder.add_breakpoint(narrow)
        return holder

    def _facts(self, device):
        """A small card of what is true about the device right now."""
        card = Gtk.Grid(column_spacing=16, row_spacing=12, css_classes=["facts"])
        rows = []

        def fact(title, value_widget):
            card.attach(Gtk.Label(label=title, xalign=0, css_classes=["fact-name"]), 0, len(rows), 1, 1)
            value_widget.set_halign(Gtk.Align.END)
            value_widget.set_hexpand(True)
            card.attach(value_widget, 1, len(rows), 1, 1)
            rows.append(title)

        level = Gtk.Box(spacing=6)
        battery, percent = Battery(), Gtk.Label(css_classes=["fact-value"])
        level.append(battery)
        level.append(percent)
        fact("Battery", level)
        link = Gtk.Label(css_classes=["fact-value"])
        fact("Connection", link)
        host = Gtk.Label(css_classes=["fact-value"], ellipsize=Pango.EllipsizeMode.END, max_width_chars=16)
        if device["state"].get("hosts"):
            fact("Easy-Switch", host)
        speed = Gtk.Label(css_classes=["fact-value"])
        if "dpi" in device["state"]:
            fact("Sensitivity", speed)

        def sync():
            current = next((d for d in self.state["devices"] if d["key"] == device["key"]), device)
            state = current.get("state", {})
            charge = state.get("battery")
            if charge:
                low = not charge["charging"] and charge["percent"] <= self.config["low_battery"]
                battery.set(charge["percent"], charge["charging"], low)
                percent.set_label(f"{charge['percent']}%" + (", charging" if charge["charging"] else ""))
            else:
                percent.set_label("Unknown")
            battery.set_visible(bool(charge))
            hosts = state.get("hosts") or []
            index = next((i for i, h in enumerate(hosts) if h["current"]), None)
            name = hosts[index]["name"] if index is not None else ""
            link.set_label("Receiver" if "receiver" in name.lower() else "Bluetooth" if hosts else "Connected")
            host.set_label(f"{index + 1} of {len(hosts)}" if index is not None else "Unknown")
            if "dpi" in state:
                speed.set_label(f"{self._value(current, 'dpi')} DPI")
        self._syncs.append(sync)
        return card

    @staticmethod
    def _preferences(groups):
        """Settings groups in a column that starts at the page's left margin, under the header."""
        column = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=28, margin_top=20, margin_bottom=32,
                         margin_start=24, margin_end=24)
        for group in groups:
            column.append(group)
        clamp = Adw.Clamp(child=column, maximum_size=760, tightening_threshold=760, halign=Gtk.Align.START,
                          hexpand=True)
        return Gtk.ScrolledWindow(child=clamp, hscrollbar_policy=Gtk.PolicyType.NEVER, vexpand=True,
                                  css_classes=["settings"])

    @staticmethod
    def _preferences_columns(left, right):
        """Two columns of settings groups that use the page's width; one column when the window is narrow."""
        flow = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, homogeneous=True, min_children_per_line=1,
                           max_children_per_line=2, column_spacing=32, row_spacing=28, valign=Gtk.Align.START,
                           margin_top=20, margin_bottom=32, margin_start=24, margin_end=24,
                           css_classes=["settings-columns"])
        for groups in (left, right):
            column = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=28, width_request=380,
                             valign=Gtk.Align.START)
            for group in groups:
                column.append(group)
            flow.append(column)
        child = flow.get_first_child()
        while child:
            child.set_focusable(False)  # the groups inside take focus, not the cells
            child.set_valign(Gtk.Align.START)
            child = child.get_next_sibling()
        clamp = Adw.Clamp(child=flow, maximum_size=1240, tightening_threshold=1240, halign=Gtk.Align.START,
                          hexpand=True)
        return Gtk.ScrolledWindow(child=clamp, hscrollbar_policy=Gtk.PolicyType.NEVER, vexpand=True,
                                  css_classes=["settings"])

    def _workbench(self, plate, inspector, above=None):
        """A plate with its inspector beside it, or sliding over it when narrow."""
        split = Adw.OverlaySplitView(sidebar=Adw.Bin(child=inspector, margin_end=24, margin_bottom=24, margin_start=8, margin_top=16),
                                     sidebar_position=Gtk.PackType.END, min_sidebar_width=330, max_sidebar_width=360,
                                     sidebar_width_fraction=0.32, css_classes=["workbench"])
        left = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12, margin_start=24, margin_bottom=24,
                       margin_top=16)
        if above:
            left.append(above)
        plate.set_vexpand(True)
        left.append(Gtk.ScrolledWindow(child=plate, vexpand=True))
        split.set_content(left)
        holder = Adw.BreakpointBin(child=split, width_request=400, height_request=300)
        narrow = Adw.Breakpoint.new(Adw.BreakpointCondition.parse("max-width: 900px"))
        narrow.add_setter(split, "collapsed", True)
        narrow.connect("apply", lambda _b: (split.set_show_sidebar(False), left.set_margin_end(24)))
        narrow.connect("unapply", lambda _b: (split.set_show_sidebar(True), left.set_margin_end(0)))
        holder.add_breakpoint(narrow)
        for button in plate.buttons.values():
            button.connect("clicked", lambda _b: split.set_show_sidebar(True) if split.get_collapsed() else None)
        self._syncs += [plate.sync, inspector.sync]
        return holder

    # --- buttons and keys

    @property
    def profile(self):
        profiles = self.config["profiles"]
        return next((p for p in profiles if p["id"] == self.profile_id), profiles[0])

    def _page_bindings(self, device):
        key, page_id = device["key"], self.selected
        raw = {c["key"]: c["raw_xy"] for c in device["controls"]}
        names = {c["key"]: c["name"] for c in device["controls"]}
        if device["thumb_wheel"]:
            names.update(PSEUDO)
        own = lambda part: self.profile["bindings"].get(key, {}).get(part)  # noqa: E731
        base = lambda part: self.config["profiles"][0]["bindings"].get(key, {}).get(part)  # noqa: E731

        def put(profile_id, part, action):
            profiles = self.config["profiles"]
            profile = next((p for p in profiles if p["id"] == profile_id), None)
            if profile:
                bindings = profile["bindings"].setdefault(key, {})
                if action is None or (action["type"] == "default" and profile is profiles[0]):
                    bindings.pop(part, None)
                else:
                    bindings[part] = action

        def store(part, action):
            before, profile_id = copy.deepcopy(own(part)), self.profile_id
            put(profile_id, part, action)
            self.commit(f"{names[part]} set to {describe(own(part) or base(part), self.config['sequences'])}",
                        lambda: put(profile_id, part, before))

        def text(part):
            action = own(part) or base(part)
            if not action or action["type"] == "default":
                return "Default", own(part) is not None
            return describe(action, self.config["sequences"]), own(part) is not None

        inspector = Inspector(lambda: self.config["sequences"])

        def select(part):
            self.parts[page_id] = part
            inspector.show(Target(
                names[part], own=lambda: own(part), base=lambda: base(part), store=lambda a: store(part, a),
                inherits=self.profile_id != "default", gestures=raw.get(part, False), hosts=device["state"].get("hosts", [])))
        stage = self._stage(device, list(names.items()), text, select)
        remembered = self.parts.get(page_id)
        stage.select(remembered if remembered in names else stage.parts[0][0])
        return self._workbench(stage, inspector, self._scope_bar())

    # --- pictures

    def _stage(self, device, parts, text, select):
        keys = [k for k, _n in parts]
        model = mouse_drawing(device)
        if model and all(k in model[1] for k in keys):
            return DeviceStage(parts, text, select, Picture(model[0]), model[1])
        layout = layout_for(device["name"])
        if device["kind"] == "keyboard" and len(keyboard_slots(device["controls"], layout)) == len(keys):
            return KeyboardStage(parts, text, select, device["controls"], layout)
        return PartList(parts, text, select)

    def _scope_bar(self):
        """Chooses which application the bindings are for."""
        box = Gtk.Box(spacing=6, css_classes=["scope"])
        box.append(Gtk.Label(label="Bindings for", css_classes=["dim-label"], margin_end=4))
        icons, first = app_icons(), None
        segments = Gtk.Box(spacing=2, css_classes=["segments"])
        for profile in self.config["profiles"]:
            inner = Gtk.Box(spacing=8)
            found = next((icons[m] for m in profile["match"] if m in icons), None)
            if found:
                inner.append(Gtk.Image(gicon=found, pixel_size=18))
            inner.append(Gtk.Label(label=profile["name"], ellipsize=Pango.EllipsizeMode.END, max_width_chars=18))
            button = Gtk.ToggleButton(child=inner, active=profile["id"] == self.profile_id, tooltip_text=profile["name"])
            if first:
                button.set_group(first)
            first = first or button
            button.connect("toggled", lambda b, i=profile["id"]: self._choose_profile(i) if b.get_active() else None)
            segments.append(button)
        box.append(segments)
        add = Gtk.Button(icon_name="list-add-symbolic", tooltip_text="Add an application",
                         css_classes=["flat", "circular"], valign=Gtk.Align.CENTER)
        add.connect("clicked", lambda _b: AppDialog(self.state["app"], self._add_profile).present(self))
        box.append(add)
        if self.profile_id != "default":
            remove = Gtk.Button(icon_name=icon("user-trash-symbolic", "edit-delete-symbolic"),
                                css_classes=["flat", "circular"], valign=Gtk.Align.CENTER,
                                tooltip_text=f"Remove {self.profile['name']}")
            remove.connect("clicked", lambda _b: self._remove_profile())
            box.append(remove)
        return Gtk.ScrolledWindow(child=box, vscrollbar_policy=Gtk.PolicyType.NEVER, hexpand=True,
                                  propagate_natural_width=True)

    def _choose_profile(self, profile_id):
        if profile_id != self.profile_id:
            self.profile_id = profile_id
            GLib.idle_add(lambda: self.refresh() and False)

    def _add_profile(self, name, match):
        existing = next((p for p in self.config["profiles"] if set(p["match"]) & set(match)), None)
        if existing:
            self.profile_id = existing["id"]
            return self.refresh()
        new = {"id": uuid.uuid4().hex[:8], "name": name, "match": match, "bindings": {}}
        self.config["profiles"].append(new)
        self.profile_id = new["id"]
        self.commit(f"Added {name}. Choose a part to change it only for this application.")

    def _remove_profile(self):
        profile = self.profile
        index = self.config["profiles"].index(profile)
        self.config["profiles"].remove(profile)
        self.profile_id = "default"
        self.commit(f"Removed {profile['name']}", lambda: self.config["profiles"].insert(index, profile))

    # --- settings rows. Each shows the saved value, or else what the device reports.

    def _value(self, device, name, fallback=None):
        saved = self.config["devices"].get(device["key"], {}).get("settings", {})
        if name in saved:
            return saved[name]
        live = next((d for d in self.state["devices"] if d["key"] == device["key"]), device)
        return live.get("state", {}).get(name, fallback)

    def _store(self, device, name, value, delay=0):
        if self._syncing or value == self._value(device, name):
            return
        # Look the settings up now: the agent may have sent a new config since the page was built.
        self.config["devices"].setdefault(device["key"], {"settings": {}}).setdefault("settings", {})[name] = value
        self.commit(delay=delay)

    def _switch(self, group, device, name, title, subtitle="", enabled=None, fallback=None, why_off=""):
        """A switch row. When `enabled` says no, the subtitle tells why (`why_off`)."""
        item = Adw.SwitchRow(title=title, subtitle=subtitle)
        item.connect("notify::active", lambda r, _p: self._store(device, name, r.get_active()))

        def sync():
            usable = enabled() if enabled else True
            item.set_active(bool(self._value(device, name, fallback)))
            item.set_sensitive(usable)
            item.set_subtitle(subtitle if usable or not why_off else why_off)
        self._syncs.append(sync)
        group.add(item)

    def _slider(self, group, device, name, title, subtitle, low, high, step, digits=0, show=None, fallback=0,
                enabled=None, marks=(), why_off=""):
        item = Adw.ActionRow(title=title, subtitle=subtitle)
        scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, low, high, step)
        scale.set_size_request(230, -1)
        scale.set_valign(Gtk.Align.CENTER)
        scale.set_digits(digits)
        scale.update_property([Gtk.AccessibleProperty.LABEL], [title])
        for mark in marks:
            scale.add_mark(mark, Gtk.PositionType.BOTTOM, None)
        keep_page_scrolling(scale)
        value = Gtk.Label(xalign=1, width_chars=6, css_classes=["numeric"])
        show = show or (lambda v: f"{v:.{digits}f}")

        def changed(widget):
            number = low + round((widget.get_value() - low) / step) * step
            number = round(number, digits) if digits else int(number)
            value.set_label(show(number))
            self._store(device, name, number, delay=250)
        scale.connect("value-changed", changed)

        def sync():
            number = max(low, min(high, self._value(device, name, fallback)))
            scale.set_value(number)
            value.set_label(show(number))
            usable = enabled() if enabled else True
            item.set_sensitive(usable)
            item.set_subtitle(subtitle if usable or not why_off else why_off)
        self._syncs.append(sync)
        item.add_suffix(value)
        item.add_suffix(scale)
        group.add(item)

    def _pointer_group(self, device):
        values = device.get("dpi_values")
        if not values:
            return None
        group = Adw.PreferencesGroup(title="Pointer")
        step = values[1] - values[0] if len(values) > 1 else 1
        self._slider(group, device, "dpi", "Sensitivity", "DPI. Higher moves the pointer further.",
                     values[0], values[-1], step, marks=[v for v in (1000, 2000, 4000) if v < values[-1]])
        if any(c.get("raw_xy") for c in device["controls"]):
            self._slider(group, device, "gesture_mm", "Gesture distance",
                         "Move this far while holding the gesture button, then let go",
                         3, 15, 1, show=lambda v: f"{v:g} mm", fallback=5)
        return group

    def _wheel_group(self, device):
        state = device["state"]
        if "wheel_invert" not in state and "smartshift" not in state:
            return None
        group = Adw.PreferencesGroup(title="Scroll wheel")
        if "smartshift" in state:
            self._switch(group, device, "ratchet", "Ratchet", "The wheel clicks into notches. Turn off to spin freely.")
            self._slider(group, device, "smartshift", "Free spin after a flick", "How fast the flick must be",
                         1, 51, 1, show=lambda v: "Never" if v > 50 else str(v),
                         enabled=lambda: bool(self._value(device, "ratchet")))
        if "wheel_invert" in state:
            self._switch(group, device, "wheel_invert", "Natural scrolling", "Content moves with your finger")
            self._switch(group, device, "smooth", "Smooth scrolling", "Scroll in fine steps, at the speed you choose")
            self._slider(group, device, "scroll_speed", "Scroll speed", "How far each notch scrolls", 0.25, 4, 0.25, 2,
                         why_off="Turn on smooth scrolling to change it.",
                         show=lambda v: f"{v:g}×", fallback=self.state.get("scroll_factor", 1),
                         enabled=lambda: bool(self._value(device, "smooth")))
        return group

    def _thumb_group(self, device):
        if not device["thumb_wheel"]:
            return None
        group = Adw.PreferencesGroup(title="Thumb wheel")
        bound = lambda: any(p["bindings"].get(device["key"], {}).get(k)  # noqa: E731
                            for p in self.config["profiles"] for k in PSEUDO)
        self._switch(group, device, "thumb_invert", "Reverse direction")
        self._switch(group, device, "thumb_smooth", "Smooth scrolling",
                     "Scroll sideways in fine steps. Off: the system’s own steps.",
                     enabled=lambda: not bound(), fallback=False,
                     why_off="Not available while the thumb wheel runs actions. To scroll with it, set "
                             "Thumb wheel forward and back to Default on the Buttons tab.")
        self._slider(group, device, "thumb_step", "Turn per action", "How far to turn for each action. Lower is "
                     "more sensitive.", 1, 40, 1, fallback=12, enabled=bound,
                     why_off="Used when the thumb wheel runs actions. Set them on the Buttons tab.")
        self._slider(group, device, "thumb_speed", "Scroll speed", "When the wheel scrolls sideways", 0.25, 4, 0.25, 2,
                     show=lambda v: f"{v:g}×", fallback=self.state.get("scroll_factor", 1),
                     enabled=lambda: not bound(), why_off="Not used while the thumb wheel runs actions.")
        return group

    def _light_group(self, device):
        if "backlight_mode" not in device["state"]:
            return None
        group = Adw.PreferencesGroup(title="Backlight")
        modes = ["auto", "manual", "off"]
        combo = Adw.ComboRow(title="Brightness", model=Gtk.StringList.new(["Automatic", "Fixed", "Off"]))
        combo.connect("notify::selected", lambda r, _p: self._store(device, "backlight_mode", modes[r.get_selected()]))
        self._syncs.append(lambda: combo.set_selected(modes.index(self._value(device, "backlight_mode"))))
        group.add(combo)
        self._slider(group, device, "backlight_level", "Level", "For fixed brightness", 0,
                     device["backlight_levels"] - 1, 1, enabled=lambda: self._value(device, "backlight_mode") == "manual")
        return group

    def _keys_group(self, device):
        if not {"fn_swap", "disabled_keys"} & set(device["state"]):
            return None
        group = Adw.PreferencesGroup(title="Keys")
        if "fn_swap" in device["state"]:
            self._switch(group, device, "fn_swap", "Swap Fn", "Switches which functions of the top row need Fn")
        for key in device.get("lock_keys", []):
            item = Adw.SwitchRow(title=f"Turn off {key}")

            def toggled(r, _p, key=key):
                rest = set(self._value(device, "disabled_keys", [])) - {key}
                self._store(device, "disabled_keys", sorted(rest | ({key} if r.get_active() else set())))
            item.connect("notify::active", toggled)
            self._syncs.append(lambda i=item, k=key: i.set_active(k in self._value(device, "disabled_keys", [])))
            group.add(item)
        return group

    def _hosts_group(self, device):
        """Easy-Switch slots as cards, side by side like the keys on the device."""
        group = Adw.PreferencesGroup(title="Easy-Switch",
                                     description="Press the Easy-Switch button on the device to move between computers.")
        cards = Gtk.Box(spacing=12, homogeneous=True)
        for i, host in enumerate(device["state"]["hosts"]):
            card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6, css_classes=["host-card"])
            if host["current"]:
                card.add_css_class("current")
            elif not host["paired"]:
                card.add_css_class("empty")
            top = Gtk.Box()
            top.append(Gtk.Label(label=str(i + 1), css_classes=["slot-number"], valign=Gtk.Align.START))
            top.append(Gtk.Image(icon_name=icon("computer-symbolic", "video-display-symbolic"), pixel_size=32,
                                 hexpand=True, halign=Gtk.Align.END))
            card.append(top)
            name = host["name"] or ("Unnamed computer" if host["paired"] else "Empty")
            card.append(Gtk.Label(label=name, xalign=0, css_classes=["host-name"], ellipsize=Pango.EllipsizeMode.END,
                                  tooltip_text=name, margin_top=10))
            if host["current"]:
                card.append(Gtk.Label(label="This computer", xalign=0, css_classes=["host-note", "here"]))
            elif host["paired"]:
                card.append(Gtk.Label(label="Paired", xalign=0, css_classes=["host-note"]))
                button = Gtk.Button(label="Switch", halign=Gtk.Align.START, margin_top=6)
                button.connect("clicked", lambda _b, i=i: self._switch_host(device, i))
                card.append(button)
            else:
                card.append(Gtk.Label(label="Hold this Easy-Switch button for 3 seconds, then pair from the other "
                                            "computer.", xalign=0, wrap=True, css_classes=["host-note"]))
            cards.append(card)
        group.add(cards)
        return group

    def _switch_host(self, device, index):
        def yes():
            try:
                self.client.call("SwitchHost", "(si)", device["key"], index)
            except GLib.Error as error:
                self.toast(error.message)
        name = device["state"]["hosts"][index]["name"] or "the other computer"
        confirm(self, f"Switch to {name}?", f"{device['name']} will disconnect from this computer. "
                "Press its Easy-Switch button to come back.", "Switch", yes)

    def _firmware_row(self, device):
        """Installed firmware, and updates through fwupd when the vendor publishes them."""
        installed = device.get("firmware") or "Unknown"
        item = row("Firmware", installed)
        if not firmware.available():
            item.set_subtitle(f"{installed}. Install fwupd to check for updates.")
            return item
        checks = self.__dict__.setdefault("_fw_checks", {})
        views = self.__dict__.setdefault("_fw_views", {})
        busy_keys = self.__dict__.setdefault("_fw_busy", set())  # one fwupd job per device
        key = device["key"]

        def report(result):
            # The page may have been rebuilt while fwupd worked: update the row now on screen.
            if result.get("state") not in ("checking", "updating"):
                busy_keys.discard(key)
            views[key](result)
            return False
        spinner = Adw.Spinner(visible=False, valign=Gtk.Align.CENTER)
        button = Gtk.Button(valign=Gtk.Align.CENTER)
        item.add_suffix(spinner)
        item.add_suffix(button)

        def show(result):
            checks[key] = result
            busy = result.get("state") in ("checking", "updating") or (key in busy_keys and
                                                                       result.get("state") != "checking")
            spinner.set_visible(busy)
            button.set_sensitive(not busy)
            button.remove_css_class("suggested-action")
            version = result.get("installed") or installed
            state = result.get("state")
            if state == "checking":
                item.set_subtitle(f"{version}. Checking for updates…")
                button.set_label("Check for updates")
            elif state == "updating":
                item.set_subtitle(f"Updating to {result['latest']}. Keep {device['name']} switched on and connected.")
                button.set_label("Updating…")
            elif state == "update":
                item.set_subtitle(f"{version}. Version {result['latest']} is available.")
                button.set_label("Update")
                button.add_css_class("suggested-action")
            elif state == "current":
                note = " (offline, using the last catalogue)" if result.get("stale") else ""
                item.set_subtitle(f"{version}. No update for Linux{note}.\n"
                                  "Logi Options+ on Windows or macOS may have a newer one.")
                button.set_label("Check again")
            elif state in ("unknown", "error"):
                item.set_subtitle(f"{version}. {result.get('message', 'Could not check').rstrip('.')}.")
                button.set_label("Check again")
            else:
                item.set_subtitle(version)
                button.set_label("Check for updates")

        def run_check():
            if key in busy_keys:
                return
            busy_keys.add(key)
            show({"state": "checking"})
            firmware.check(device["name"], device.get("firmware"),
                           lambda result: GLib.idle_add(report, result))

        def run_update():
            if key in busy_keys or checks.get(key, {}).get("state") != "update":
                return
            busy_keys.add(key)
            result = dict(checks[key], state="updating")
            show(result)

            def finished(ok, message):
                def apply():
                    if ok:
                        self.toast(f"{device['name']} updated to {result['latest']}")
                        views[key]({"state": "checking"})
                        # The device restarts after flashing: give it time to reconnect.
                        GLib.timeout_add_seconds(8, lambda: firmware.check(
                            device["name"], None, lambda r: GLib.idle_add(report, r)) and False)
                    else:
                        report(dict(result, state="error", message=f"Update failed: {message}"))
                    return False
                GLib.idle_add(apply)
            firmware.install(result["device_id"], finished)

        def clicked(_button):
            if checks.get(key, {}).get("state") == "update":
                latest = checks[key]["latest"]
                confirm(self, f"Update {device['name']} to {latest}?",
                        f"fwupd downloads Logitech's signed firmware for {checks[key].get('installed', '')} and "
                        "installs it. This takes a few minutes. Keep the device switched on and connected, "
                        "and don't unplug the receiver until it finishes. If the device doesn't come back, "
                        "switch it off and on.", "Update", run_update)
            else:
                run_check()
        button.connect("clicked", clicked)
        views[key] = show
        show(checks.get(key, {}))
        return item

    def _about_groups(self, device):
        about = Adw.PreferencesGroup(title="About this device")
        about.add(row("Model", device["name"]))
        about.add(self._firmware_row(device))
        controls = len(device["controls"])
        if controls:
            about.add(row("Programmable keys" if device["kind"] == "keyboard" else "Programmable buttons", str(controls)))
        values = device.get("dpi_values")
        if values:
            about.add(row("Pointer sensitivity", f"{values[0]} to {values[-1]} DPI"))
        if device.get("wheel_multiplier"):
            about.add(row("Scroll wheel", f"High resolution, {device['wheel_multiplier']} steps per notch"))
        if device.get("thumb_wheel"):
            about.add(row("Thumb wheel", "Yes"))
        if device.get("backlight_levels"):
            about.add(row("Backlight", f"{device['backlight_levels']} levels, automatic or fixed"))

        knurl = Adw.PreferencesGroup(title="Knurl")
        forget = Gtk.Button(label="Reset", valign=Gtk.Align.CENTER)

        def clicked(_button):
            entry = self.config["devices"].setdefault(device["key"], {"settings": {}})
            before, entry["settings"] = entry["settings"], {}
            self.commit("Saved settings cleared",
                        lambda: self.config["devices"][device["key"]].__setitem__("settings", before))
        forget.connect("clicked", clicked)
        item = row("Saved settings", "Knurl stops applying pointer, wheel and keyboard settings. Bindings stay.")
        item.add_suffix(forget)
        self._syncs.append(lambda: forget.set_sensitive(
            bool(self.config["devices"].get(device["key"], {}).get("settings"))))
        knurl.add(item)
        return [about, knurl]

    # --- action ring

    def _page_ring(self):
        button = Gtk.Button(label="Open ring")
        button.connect("clicked", lambda _b: self.client.call("ShowRing"))
        self.action_bin.set_child(button)

        def put(index, action):
            self.config["ring"][index] = action

        def store(index, action):
            before = self.config["ring"][index]
            put(index, action)
            self.commit(f"{SLICES[index]} set to {describe(action, self.config['sequences'])}", lambda: put(index, before))
        inspector = Inspector(lambda: self.config["sequences"])

        def select(part):
            self.parts["ring"], index = part, int(part)
            inspector.show(Target(f"{SLICES[index]} slice", own=lambda: self.config["ring"][index],
                                  store=lambda a: store(index, a), default=False))
        plate = RingStage([(str(i), n) for i, n in enumerate(SLICES)],
                          lambda k: (describe(self.config["ring"][int(k)], self.config["sequences"]), True), select,
                          lambda k: action_icon(self.config["ring"][int(k)]))
        plate.select(self.parts.get("ring", "0"))
        return self._workbench(plate, inspector)

    # --- sequences

    def _page_sequences(self):
        new = Gtk.Button(label="New sequence")
        new.connect("clicked", lambda _b: text_dialog(self, "New sequence", "Name", "", self._new_sequence))
        if not self.config["sequences"]:
            new.set_halign(Gtk.Align.CENTER)
            new.set_css_classes(["pill", "suggested-action"])
            return Adw.StatusPage(icon_name=icon("view-list-ordered-symbolic", "view-list-symbolic"),
                                  title="Run several actions with one press", child=new,
                                  description="Open your apps, type a reply or chain shortcuts, "
                                              "then assign the sequence to any button.")
        self.action_bin.set_child(new)
        return self._preferences([self._sequence_group(s["id"]) for s in self.config["sequences"]])

    def _sequence(self, sequence_id):
        return next(s for s in self.config["sequences"] if s["id"] == sequence_id)

    def _sequence_group(self, sequence_id):
        sequence = self._sequence(sequence_id)
        group = Adw.PreferencesGroup(title=GLib.markup_escape_text(sequence["name"]))
        tools = Gtk.Box(spacing=4)
        tools.append(self._tool("Rename", lambda: text_dialog(
            self, "Rename sequence", "Name", "", lambda name: self._rename(sequence_id, name), sequence["name"]),
            "document-edit-symbolic", "edit-symbolic"))
        tools.append(self._tool("Delete sequence", lambda: self._delete_sequence(sequence_id),
                                "user-trash-symbolic", "edit-delete-symbolic"))
        group.set_header_suffix(tools)
        last = len(sequence["steps"]) - 1
        for i, step in enumerate(sequence["steps"]):
            item = row(describe(step))
            item.add_prefix(Gtk.Label(label=str(i + 1), width_chars=2, css_classes=["dim-label", "numeric"]))
            up = self._tool("Move up", lambda i=i: self._move_step(sequence_id, i, i - 1), "go-up-symbolic")
            down = self._tool("Move down", lambda i=i: self._move_step(sequence_id, i, i + 1), "go-down-symbolic")
            up.set_sensitive(i > 0)
            down.set_sensitive(i < last)
            for button in (up, down, self._tool("Remove step", lambda i=i: self._move_step(sequence_id, i, None),
                                                "user-trash-symbolic", "edit-delete-symbolic")):
                item.add_suffix(button)
            group.add(item)
        group.add(row("Add step…", "", lambda: LibraryDialog(
            "Add step", lambda a: self._add_step(sequence_id, a), default=False, steps=True).present(self), "list-add-symbolic"))
        return group

    @staticmethod
    def _tool(tip, on_click, *symbols):
        button = Gtk.Button(icon_name=icon(*symbols), tooltip_text=tip, css_classes=["flat"], valign=Gtk.Align.CENTER)
        button.connect("clicked", lambda _b: on_click())
        return button

    def _new_sequence(self, name):
        self.config["sequences"].append({"id": uuid.uuid4().hex[:8], "name": name, "steps": []})
        self.commit()

    def _rename(self, sequence_id, name):
        self._sequence(sequence_id)["name"] = name
        self.commit()

    def _delete_sequence(self, sequence_id):
        sequence = self._sequence(sequence_id)
        index = self.config["sequences"].index(sequence)
        self.config["sequences"].remove(sequence)
        self.commit(f"Deleted {sequence['name']}", lambda: self.config["sequences"].insert(index, sequence))

    def _add_step(self, sequence_id, action):
        self._sequence(sequence_id)["steps"].append(action)
        self.commit()

    def _move_step(self, sequence_id, index, to):
        steps = self._sequence(sequence_id)["steps"]
        step = steps.pop(index)
        if to is None:
            return self.commit("Step removed", lambda: self._sequence(sequence_id)["steps"].insert(index, step))
        steps.insert(to, step)
        self.commit()

    # --- general

    def _page_general(self):
        alerts = Adw.PreferencesGroup(title="Battery")
        low = Adw.SpinRow.new_with_range(0, 50, 5)
        low.set_title("Warn below")
        low.set_subtitle("Percent. Set 0 for no warning.")

        def changed(r, _p):
            if not self._syncing and int(r.get_value()) != self.config["low_battery"]:
                self.config["low_battery"] = int(r.get_value())
                self.commit(delay=250)
        low.connect("notify::value", changed)
        self._syncs.append(lambda: low.set_value(self.config["low_battery"]))
        alerts.add(low)
        tray = Adw.SwitchRow(title="Show in the system tray",
                             subtitle="Device batteries beside your computer's battery. Click it to open Knurl.")

        def toggled(r, _p):
            if not self._syncing and r.get_active() != self.config.get("tray", True):
                self.config["tray"] = r.get_active()
                self.commit()
        tray.connect("notify::active", toggled)
        self._syncs.append(lambda: tray.set_active(self.config.get("tray", True)))
        alerts.add(tray)

        files = Adw.PreferencesGroup(title="Settings file")
        for title, subtitle, label, click in (
                ("Back up", "Save every setting and binding to a file", "Back up…", self._backup),
                ("Restore", "Replace the current settings with a backup", "Restore…", self._restore),
                ("Import from Solaar", "Copy button bindings from Solaar’s rules", "Import", self._import),
                ("Import from LogiOps", "Copy bindings and settings from logid.cfg", "Import", self._import_logiops)):
            item, button = row(title, subtitle), Gtk.Button(label=label, valign=Gtk.Align.CENTER)
            button.connect("clicked", lambda _b, c=click: c())
            item.add_suffix(button)
            files.add(item)
        about = Adw.PreferencesGroup(title="About")
        service = self._service_group()
        about.add(row(f"Knurl {__version__}", "An independent project, not affiliated with or endorsed by Logitech"))
        about.add(row("Said “nurl”", "The K is silent, as in knob. A knurl is the fine ridged grip cut into a metal wheel."))
        return self._preferences_columns([alerts, service], [files, about])

    def _service_group(self):
        """The background service and the system parts, with ways to restart and install them."""
        group = Adw.PreferencesGroup(title="Background service")
        restart = Gtk.Button(label="Restart", valign=Gtk.Align.CENTER)

        def do_restart(_button):
            restart.set_sensitive(False)
            self._starting = 1  # the window waits for it to come back instead of starting it again

            def done(error):
                restart.set_sensitive(True)
                if error:
                    self.toast(f"Couldn’t restart: {error}")
            self.client.start_service(done, "RestartUnit")
        restart.connect("clicked", do_restart)
        item = row("Running", "Applies your settings and bindings, also with this window closed")
        item.add_suffix(restart)
        group.add(item)

        access_row, sleep_row = row("Device access", ""), row("Bolt keyboard sleep fix", "")
        install = Gtk.Button(label="Install…", valign=Gtk.Align.CENTER)
        parts = row("System parts", "Installing asks for your password, because they change system files.")
        parts.add_suffix(install)

        def show():
            access, sleep, needed = system.status()
            access_row.set_subtitle(access)
            sleep_row.set_subtitle(sleep + ". It stops the keyboard waking the computer right after it sleeps."
                                   if sleep == "Not installed" else sleep)
            parts.set_visible(needed)

        def clicked(_button):
            install.set_sensitive(False)

            def done(ok, message):
                install.set_sensitive(True)
                show()
                self.toast("System parts installed" if ok else (message or "Not installed"))
            system.install(done)
        install.connect("clicked", clicked)
        for item in (access_row, sleep_row, parts):
            group.add(item)
        show()
        return group

    def _replace(self, config, message):
        before, self.config = self.config, config
        self.profile_id = "default"
        self.commit(message, lambda: setattr(self, "config", before))

    def _import(self):
        config = copy.deepcopy(self.config)
        try:
            imported, steps, skipped = solaar.load()
            count = solaar.merge(config, imported, steps)
        except FileNotFoundError:
            return self.toast("No Solaar rules found")
        except Exception as error:  # a hand-edited YAML file can fail in many ways
            return self.toast(f"Solaar’s rules could not be read: {error}")
        self._replace(config, f"Imported {count} bindings" + (f", skipped {skipped} rules" if skipped else ""))

    def _import_logiops(self):
        config = copy.deepcopy(self.config)
        try:
            bindings, settings, skipped = logiops.load()
            count = logiops.merge(config, bindings, settings)
        except FileNotFoundError:
            return self.toast("No LogiOps settings found (/etc/logid.cfg)")
        except Exception as error:  # a hand-edited file can fail in many ways
            return self.toast(f"LogiOps settings could not be read: {error}")
        if not count and not any(settings.values()):
            return self.toast("Nothing to import: no device in logid.cfg matches a device Knurl knows")
        changed = sum(len(v) for k, v in settings.items()
                      if any(d.get("name", "").lower() == k.lower() for d in config["devices"].values()))
        parts = [f"{count} bindings"] + ([f"{changed} settings"] if changed else [])
        self._replace(config, "Imported " + " and ".join(parts) + (f", skipped {skipped}" if skipped else ""))

    def _file(self, save, done):
        dialog = Gtk.FileDialog(initial_name="knurl-settings.json")

        def finished(_dialog, result):
            try:
                file = dialog.save_finish(result) if save else dialog.open_finish(result)
                done(file.get_path())
            except GLib.Error:
                pass  # cancelled
            except (OSError, ValueError) as error:
                self.toast(str(error))
        (dialog.save if save else dialog.open)(self, None, finished)

    def _backup(self):
        self._file(True, lambda path: (cfg.save(path, self.config), self.toast("Settings backed up")))

    def _restore(self):
        self._file(False, lambda path: self._replace(
            cfg.validate(json.loads(Path(path).read_text())), "Settings restored"))


class App(Adw.Application):
    def __init__(self):
        super().__init__(application_id=APP_ID)

    def do_activate(self):
        windows = self.get_windows()
        window = windows[0] if windows else None
        if not window:
            theme.install()
            window = Window(self, Client())
            for name, keys, callback in (("close", "<Control>w", window.close), ("quit", "<Control>q", self.quit)):
                action = Gio.SimpleAction.new(name, None)
                action.connect("activate", lambda *_a, c=callback: c())
                self.add_action(action)
                self.set_accels_for_action(f"app.{name}", [keys])
        window.present()
