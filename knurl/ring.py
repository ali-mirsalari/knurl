"""The action ring: eight actions around the pointer."""

import math

import gi

gi.require_version("Gdk", "4.0")
gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
import cairo  # noqa: E402
from gi.repository import Gdk, GLib, Gtk  # noqa: E402

from .actions import describe  # noqa: E402

INNER, OUTER = 46, 168
CSS = b"window.knurl-ring { background: transparent; }"


def sector(dx, dy, count=8):
    """Which slice an offset points at (0 is the top, clockwise), or None in the hub."""
    if math.hypot(dx, dy) < INNER:
        return None
    turn = (math.atan2(dx, -dy) / math.tau) % 1
    return int(turn * count + 0.5) % count


class Ring(Gtk.Window):
    def __init__(self, on_choose):
        super().__init__(title="Knurl ring", decorated=False, css_classes=["knurl-ring"])
        self.on_choose, self.labels, self.actions = on_choose, [], []
        self.center, self.hover = None, None
        provider = Gtk.CssProvider()
        provider.load_from_data(CSS)
        Gtk.StyleContext.add_provider_for_display(Gdk.Display.get_default(), provider, 600)
        self.area = Gtk.DrawingArea()
        self.area.set_draw_func(self._draw)
        self.set_child(self.area)
        motion = Gtk.EventControllerMotion()
        motion.connect("enter", self._moved)
        motion.connect("motion", self._moved)
        click = Gtk.GestureClick()
        click.connect("pressed", self._clicked)
        keys = Gtk.EventControllerKey()
        keys.connect("key-pressed", self._key)
        for controller in (motion, click, keys):
            self.add_controller(controller)
        self.connect("close-request", lambda _w: self.dismiss() or True)

    def toggle(self, actions, sequences):
        if self.get_visible():
            return self.dismiss()
        self.actions, self.labels = actions, [describe(a, sequences) for a in actions]
        self.center = self.hover = None
        self.fullscreen()
        self.present()
        GLib.timeout_add(200, self._fallback_center)

    def _fallback_center(self):
        if self.get_visible() and self.center is None:
            self._place(self.get_width() / 2, self.get_height() / 2)
        return False

    def _place(self, x, y):
        edge = OUTER + 8
        self.center = (max(edge, min(self.get_width() - edge, x)), max(edge, min(self.get_height() - edge, y)))
        self.area.queue_draw()

    def dismiss(self):
        self.set_visible(False)

    def _moved(self, _controller, x, y):
        # Wayland hides the pointer position until it enters our window, which
        # happens as soon as the window appears under it.
        if self.center is None:
            return self._place(x, y)
        hover = sector(x - self.center[0], y - self.center[1])
        if hover != self.hover:
            self.hover = hover
            self.area.queue_draw()

    def _choose(self, index):
        self.dismiss()
        if index is not None:
            # Let focus return to the previous window before sending keys to it.
            GLib.timeout_add(150, lambda: self.on_choose(self.actions[index]) and False)

    def _clicked(self, _gesture, _n, x, y):
        self._choose(sector(x - self.center[0], y - self.center[1]) if self.center else None)

    def _key(self, _controller, keyval, _code, _state):
        if keyval == Gdk.KEY_Escape:
            self.dismiss()
        elif Gdk.KEY_1 <= keyval <= Gdk.KEY_8:
            self._choose(keyval - Gdk.KEY_1)
        return True

    def _draw(self, _area, ctx, _w, _h):
        if not self.center:
            return
        ctx.translate(*self.center)
        count = len(self.labels)
        # A dark disc, slices with even gaps, and a hub that names the slice under the pointer.
        ctx.arc(0, 0, OUTER + 8, 0, math.tau)
        ctx.set_source_rgba(0.08, 0.085, 0.095, 0.92)
        ctx.fill_preserve()
        ctx.set_source_rgba(1, 1, 1, 0.08)
        ctx.set_line_width(1)
        ctx.stroke()
        ctx.select_font_face("Adwaita Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_NORMAL)
        for i, label in enumerate(self.labels):
            segment(ctx, i, count, OUTER, INNER + 10)
            fill_segment(ctx, *((0.96, 0.96, 0.97, 1) if i == self.hover else (1, 1, 1, 0.07)))
            ctx.set_source_rgb(*((0.08, 0.08, 0.1) if i == self.hover else (0.92, 0.93, 0.95)))
            ctx.set_font_size(12)
            middle = i * math.tau / count - math.pi / 2
            lines = wrap(label)
            x, y = math.cos(middle) * (OUTER + INNER + 10) / 2, math.sin(middle) * (OUTER + INNER + 10) / 2
            for n, line in enumerate(lines):
                width = ctx.text_extents(line).x_advance
                ctx.move_to(x - width / 2, y + 4 + (n - (len(lines) - 1) / 2) * 15)
                ctx.show_text(line)
        ctx.arc(0, 0, INNER, 0, math.tau)
        ctx.set_source_rgba(1, 1, 1, 0.07)
        ctx.fill()
        ctx.set_source_rgba(0.92, 0.93, 0.95, 0.9)
        ctx.set_font_size(10)
        hint = "Esc" if self.hover is None else str(self.hover + 1)
        width = ctx.text_extents(hint).x_advance
        ctx.move_to(-width / 2, 4)
        ctx.show_text(hint)


def segment(ctx, index, count, outer, inner, gap=6.0, corner=7.0):
    """Trace one rounded slice of a ring, with an even gap to its neighbours.

    The path is traced inset by `corner` and then stroked that wide with round
    joins, which rounds its corners without changing its size."""
    step = math.tau / count
    middle = index * step - math.pi / 2
    o, i, g = outer - corner, inner + corner, gap / 2 + corner
    ctx.new_path()
    ctx.arc(0, 0, o, middle - step / 2 + g / o, middle + step / 2 - g / o)
    ctx.arc_negative(0, 0, i, middle + step / 2 - g / i, middle - step / 2 + g / i)
    ctx.close_path()
    ctx.set_line_join(cairo.LINE_JOIN_ROUND)
    ctx.set_line_width(corner * 2)


def fill_segment(ctx, red, green, blue, alpha=1.0):
    """Fill the traced slice as one layer, so its rounded edge isn't darker where fill and stroke overlap."""
    ctx.push_group()
    ctx.set_source_rgb(red, green, blue)
    ctx.fill_preserve()
    ctx.stroke()
    ctx.pop_group_to_source()
    ctx.paint_with_alpha(alpha)


def wrap(text, width=12, lines=3):
    """Break a label into short lines, ending with an ellipsis if it is too long."""
    out = [""]
    for word in text.split():
        if out[-1] and len(out[-1]) + len(word) >= width:
            out.append("")
        out[-1] = f"{out[-1]} {word}".strip()
    out = [line if len(line) <= width + 2 else line[:width] + "…" for line in out]
    return out if len(out) <= lines else out[:lines - 1] + [out[lines - 1] + "…"]
